// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/access/AccessControl.sol";

/**
 * @title CivicLedger
 * @notice Tamper-evident smart contract registry for public grievance tracking,
 *         full 11-state lifecycle auditing, evidence anchoring, SLA escalation,
 *         and citizen upvote verification, secured with OpenZeppelin AccessControl.
 */
contract CivicLedger is AccessControl {
    bytes32 public constant OPERATOR_ROLE = keccak256("OPERATOR_ROLE");
    bytes32 public constant AUDITOR_ROLE = keccak256("AUDITOR_ROLE");

    enum ComplaintStatus {
        Submitted,            // 0
        UnderReview,          // 1
        Verified,             // 2
        Assigned,             // 3
        InProgress,           // 4
        Resolved,             // 5
        CitizenConfirmation,  // 6
        Closed,               // 7
        Rejected,             // 8
        Reopened,             // 9
        Escalated             // 10
    }

    struct ComplaintRecord {
        uint256 id;
        bytes32 complaintHash;
        string trackingCode;
        string category;
        uint8 priority;
        string evidenceDigest;
        uint256 createdAt;
        uint256 slaDeadline;
        uint256 updatedAt;
        ComplaintStatus status;
        uint256 upvoteCount;
        bool escalated;
        address recordedBy;
    }

    struct AuditEntry {
        ComplaintStatus status;
        string remarkDigest;
        string evidenceDigest;
        address actor;
        uint256 timestamp;
    }

    error Unauthorized();
    error ComplaintNotFound();
    error InvalidStatus();
    error InvalidPriority();
    error EmptyHash();
    error DuplicateComplaintHash();
    error AlreadyUpvoted();
    error AlreadyEscalated();
    error SameStatusTransition();

    uint256 private nextId = 1;

    mapping(uint256 => ComplaintRecord) private complaints;
    mapping(uint256 => AuditEntry[]) private auditTrails;
    mapping(uint256 => mapping(bytes32 => bool)) public hasUpvoted;
    mapping(string => uint256) public trackingCodeToId;
    mapping(bytes32 => uint256) public hashToId;

    event OperatorUpdated(address indexed operator, bool authorized);
    event AuditorUpdated(address indexed auditor, bool authorized);
    event ComplaintRegistered(
        uint256 indexed onChainId,
        string trackingCode,
        bytes32 indexed complaintHash,
        string category,
        uint8 priority,
        uint256 slaDeadline,
        uint256 timestamp
    );
    event StatusUpdated(
        uint256 indexed onChainId,
        ComplaintStatus oldStatus,
        ComplaintStatus newStatus,
        string remarkDigest,
        string evidenceDigest,
        address indexed actor,
        uint256 timestamp
    );
    event ComplaintUpvoted(
        uint256 indexed onChainId,
        bytes32 indexed citizenHash,
        uint256 newCount,
        uint256 timestamp
    );
    event ComplaintEscalated(
        uint256 indexed onChainId,
        string reasonDigest,
        address indexed actor,
        uint256 timestamp
    );

    modifier onlyOperatorOrAuditor() {
        if (!hasRole(OPERATOR_ROLE, msg.sender) && !hasRole(AUDITOR_ROLE, msg.sender)) {
            revert Unauthorized();
        }
        _;
    }

    modifier exists(uint256 onChainId) {
        if (complaints[onChainId].id == 0) revert ComplaintNotFound();
        _;
    }

    constructor() {
        _grantRole(DEFAULT_ADMIN_ROLE, msg.sender);
        _grantRole(OPERATOR_ROLE, msg.sender);
        _grantRole(AUDITOR_ROLE, msg.sender);
        emit OperatorUpdated(msg.sender, true);
        emit AuditorUpdated(msg.sender, true);
    }

    function setOperator(address operator, bool authorized) external onlyRole(DEFAULT_ADMIN_ROLE) {
        if (authorized) {
            _grantRole(OPERATOR_ROLE, operator);
        } else {
            _revokeRole(OPERATOR_ROLE, operator);
        }
        emit OperatorUpdated(operator, authorized);
    }

    function setAuditor(address auditor, bool authorized) external onlyRole(DEFAULT_ADMIN_ROLE) {
        if (authorized) {
            _grantRole(AUDITOR_ROLE, auditor);
        } else {
            _revokeRole(AUDITOR_ROLE, auditor);
        }
        emit AuditorUpdated(auditor, authorized);
    }

    function authorizedOperators(address account) external view returns (bool) {
        return hasRole(OPERATOR_ROLE, account);
    }

    function registerComplaint(
        bytes32 complaintHash,
        string calldata trackingCode,
        string calldata category,
        uint8 priority,
        string calldata evidenceDigest,
        uint256 slaDeadline
    ) external onlyRole(OPERATOR_ROLE) returns (uint256 onChainId) {
        if (complaintHash == bytes32(0)) revert EmptyHash();
        if (hashToId[complaintHash] != 0) revert DuplicateComplaintHash();
        if (priority < 1 || priority > 4) revert InvalidPriority();

        onChainId = nextId++;
        uint256 nowTs = block.timestamp;

        complaints[onChainId] = ComplaintRecord({
            id: onChainId,
            complaintHash: complaintHash,
            trackingCode: trackingCode,
            category: category,
            priority: priority,
            evidenceDigest: evidenceDigest,
            createdAt: nowTs,
            slaDeadline: slaDeadline,
            updatedAt: nowTs,
            status: ComplaintStatus.Submitted,
            upvoteCount: 0,
            escalated: false,
            recordedBy: msg.sender
        });

        trackingCodeToId[trackingCode] = onChainId;
        hashToId[complaintHash] = onChainId;

        auditTrails[onChainId].push(
            AuditEntry({
                status: ComplaintStatus.Submitted,
                remarkDigest: "INITIAL_SUBMISSION",
                evidenceDigest: evidenceDigest,
                actor: msg.sender,
                timestamp: nowTs
            })
        );

        emit ComplaintRegistered(
            onChainId,
            trackingCode,
            complaintHash,
            category,
            priority,
            slaDeadline,
            nowTs
        );
    }

    function updateStatus(
        uint256 onChainId,
        uint8 newStatusRaw,
        string calldata remarkDigest,
        string calldata resolutionEvidenceDigest
    ) external onlyRole(OPERATOR_ROLE) exists(onChainId) {
        if (newStatusRaw > uint8(ComplaintStatus.Escalated)) revert InvalidStatus();

        ComplaintRecord storage record = complaints[onChainId];
        ComplaintStatus oldStatus = record.status;
        ComplaintStatus newStatus = ComplaintStatus(newStatusRaw);

        if (oldStatus == newStatus) revert SameStatusTransition();
        if (newStatus == ComplaintStatus.Submitted) revert InvalidStatus();

        // Closed/Rejected records can only be Reopened or Escalated
        if (oldStatus == ComplaintStatus.Closed || oldStatus == ComplaintStatus.Rejected) {
            if (newStatus != ComplaintStatus.Reopened && newStatus != ComplaintStatus.Escalated) {
                revert InvalidStatus();
            }
        }
        // Resolved records can move to CitizenConfirmation, Closed, Reopened, or Escalated
        if (oldStatus == ComplaintStatus.Resolved) {
            if (
                newStatus != ComplaintStatus.CitizenConfirmation &&
                newStatus != ComplaintStatus.Closed &&
                newStatus != ComplaintStatus.Reopened &&
                newStatus != ComplaintStatus.Escalated
            ) {
                revert InvalidStatus();
            }
        }

        record.status = newStatus;
        record.updatedAt = block.timestamp;
        if (newStatus == ComplaintStatus.Escalated) {
            record.escalated = true;
        } else if (newStatus == ComplaintStatus.Reopened) {
            record.escalated = false;
        }
        if (bytes(resolutionEvidenceDigest).length > 0) {
            record.evidenceDigest = resolutionEvidenceDigest;
        }

        auditTrails[onChainId].push(
            AuditEntry({
                status: newStatus,
                remarkDigest: remarkDigest,
                evidenceDigest: resolutionEvidenceDigest,
                actor: msg.sender,
                timestamp: block.timestamp
            })
        );

        emit StatusUpdated(
            onChainId,
            oldStatus,
            newStatus,
            remarkDigest,
            resolutionEvidenceDigest,
            msg.sender,
            block.timestamp
        );
    }

    function upvoteComplaint(
        uint256 onChainId,
        bytes32 citizenHash
    ) external onlyRole(OPERATOR_ROLE) exists(onChainId) {
        if (citizenHash == bytes32(0)) revert EmptyHash();
        if (hasUpvoted[onChainId][citizenHash]) revert AlreadyUpvoted();

        hasUpvoted[onChainId][citizenHash] = true;
        complaints[onChainId].upvoteCount += 1;
        complaints[onChainId].updatedAt = block.timestamp;

        emit ComplaintUpvoted(
            onChainId,
            citizenHash,
            complaints[onChainId].upvoteCount,
            block.timestamp
        );
    }

    function escalateComplaint(
        uint256 onChainId,
        string calldata reasonDigest
    ) external onlyOperatorOrAuditor exists(onChainId) {
        ComplaintRecord storage record = complaints[onChainId];
        if (record.status == ComplaintStatus.Escalated) revert AlreadyEscalated();

        ComplaintStatus oldStatus = record.status;
        record.escalated = true;
        record.status = ComplaintStatus.Escalated;
        record.updatedAt = block.timestamp;

        auditTrails[onChainId].push(
            AuditEntry({
                status: ComplaintStatus.Escalated,
                remarkDigest: reasonDigest,
                evidenceDigest: "",
                actor: msg.sender,
                timestamp: block.timestamp
            })
        );

        emit StatusUpdated(
            onChainId,
            oldStatus,
            ComplaintStatus.Escalated,
            reasonDigest,
            "",
            msg.sender,
            block.timestamp
        );
        emit ComplaintEscalated(onChainId, reasonDigest, msg.sender, block.timestamp);
    }

    function verifyIntegrity(
        uint256 onChainId,
        bytes32 expectedHash
    ) external view exists(onChainId) returns (bool) {
        return complaints[onChainId].complaintHash == expectedHash;
    }

    function getComplaint(
        uint256 onChainId
    ) external view exists(onChainId) returns (ComplaintRecord memory) {
        return complaints[onChainId];
    }

    function getAuditTrail(
        uint256 onChainId
    ) external view exists(onChainId) returns (AuditEntry[] memory) {
        return auditTrails[onChainId];
    }

    function getTotalComplaints() external view returns (uint256) {
        return nextId - 1;
    }
}
