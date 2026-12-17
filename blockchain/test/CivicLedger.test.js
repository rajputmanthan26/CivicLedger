const { expect } = require("chai");
const { ethers } = require("hardhat");

describe("CivicLedger Smart Contract (OpenZeppelin AccessControl)", function () {
  async function deployFixture() {
    const [owner, operator, auditor, stranger] = await ethers.getSigners();
    const CivicLedger = await ethers.getContractFactory("CivicLedger");
    const ledger = await CivicLedger.deploy();
    await ledger.waitForDeployment();
    return { ledger, owner, operator, auditor, stranger };
  }

  it("registers a complaint and verifies hash integrity", async function () {
    const { ledger, owner } = await deployFixture();
    const complaintHash = ethers.keccak256(ethers.toUtf8Bytes("CLG-2026-000001|Water leak"));
    const slaDeadline = Math.floor(Date.now() / 1000) + 86400;

    const tx = await ledger.registerComplaint(
      complaintHash,
      "CLG-2026-000001",
      "Water Supply",
      3,
      "sha256:abc123",
      slaDeadline
    );
    const receipt = await tx.wait();
    expect(receipt.status).to.equal(1);

    expect(await ledger.getTotalComplaints()).to.equal(1n);
    const record = await ledger.getComplaint(1);
    expect(record.trackingCode).to.equal("CLG-2026-000001");
    expect(record.category).to.equal("Water Supply");
    expect(record.priority).to.equal(3n);
    expect(record.recordedBy).to.equal(owner.address);

    expect(await ledger.verifyIntegrity(1, complaintHash)).to.equal(true);
    const tampered = ethers.keccak256(ethers.toUtf8Bytes("tampered"));
    expect(await ledger.verifyIntegrity(1, tampered)).to.equal(false);

    // Prevent duplicate complaint hash registration
    await expect(
      ledger.registerComplaint(complaintHash, "CLG-2026-DUP", "Water Supply", 3, "", slaDeadline)
    ).to.be.revertedWithCustomError(ledger, "DuplicateComplaintHash");
  });

  it("enforces OpenZeppelin AccessControl roles and 11-status workflow transitions", async function () {
    const { ledger, operator, stranger } = await deployFixture();
    const complaintHash = ethers.keccak256(ethers.toUtf8Bytes("CLG-2026-000002|Streetlight"));
    await ledger.registerComplaint(complaintHash, "CLG-2026-000002", "Street Lighting", 2, "", 9999999999);

    const operatorRole = await ledger.OPERATOR_ROLE();
    await expect(
      ledger.connect(stranger).updateStatus(1, 3, "remark", "")
    )
      .to.be.revertedWithCustomError(ledger, "AccessControlUnauthorizedAccount")
      .withArgs(stranger.address, operatorRole);

    await ledger.setOperator(operator.address, true);
    expect(await ledger.authorizedOperators(operator.address)).to.equal(true);

    // Submitted(0) -> Assigned(3) -> InProgress(4) -> Resolved(5) -> CitizenConfirmation(6) -> Closed(7) -> Reopened(9)
    await ledger.connect(operator).updateStatus(1, 3, "assigned-digest", "");
    await ledger.connect(operator).updateStatus(1, 4, "progress-digest", "");
    await ledger.connect(operator).updateStatus(1, 5, "resolved-digest", "sha256:proof999");

    // Resolved(5) cannot jump back to InProgress(4)
    await expect(
      ledger.connect(operator).updateStatus(1, 4, "invalid-back", "")
    ).to.be.revertedWithCustomError(ledger, "InvalidStatus");

    await ledger.connect(operator).updateStatus(1, 6, "confirm-digest", "");
    await ledger.connect(operator).updateStatus(1, 7, "closed-digest", "");
    await ledger.connect(operator).updateStatus(1, 9, "reopened-digest", "");

    const trail = await ledger.getAuditTrail(1);
    expect(trail.length).to.equal(7);
    expect(trail[3].status).to.equal(5n); // Resolved
    expect(trail[6].status).to.equal(9n); // Reopened
  });

  it("supports auditor-role SLA escalation and prevents duplicate upvotes", async function () {
    const { ledger, auditor, stranger } = await deployFixture();
    const complaintHash = ethers.keccak256(ethers.toUtf8Bytes("CLG-2026-000003|Pothole"));
    await ledger.registerComplaint(complaintHash, "CLG-2026-000003", "Roads and Potholes", 4, "", 9999999999);

    const citizenHash = ethers.keccak256(ethers.toUtf8Bytes("citizen-1"));
    await ledger.upvoteComplaint(1, citizenHash);
    await expect(
      ledger.upvoteComplaint(1, citizenHash)
    ).to.be.revertedWithCustomError(ledger, "AlreadyUpvoted");

    await expect(
      ledger.connect(stranger).escalateComplaint(1, "UNAUTHORIZED")
    ).to.be.revertedWithCustomError(ledger, "Unauthorized");

    await ledger.setAuditor(auditor.address, true);
    await ledger.connect(auditor).escalateComplaint(1, "SLA_BREACH_48H");
    const record = await ledger.getComplaint(1);
    expect(record.escalated).to.equal(true);
    expect(record.status).to.equal(10n); // Escalated
  });
});
