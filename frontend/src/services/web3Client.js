import { ethers } from "ethers";

const CIVIC_LEDGER_READ_ABI = [
  "function getTotalComplaints() external view returns (uint256)",
  "function verifyIntegrity(uint256 onChainId, bytes32 expectedHash) external view returns (bool)",
  "function getComplaint(uint256 onChainId) external view returns (tuple(uint256 id, bytes32 complaintHash, string trackingCode, string category, uint8 priority, string evidenceDigest, uint256 createdAt, uint256 slaDeadline, uint256 updatedAt, uint8 status, uint256 upvoteCount, bool escalated, address recordedBy))",
];

export async function connectBrowserWallet() {
  if (!window.ethereum) {
    throw new Error("No browser EVM wallet (e.g. MetaMask) detected. Install MetaMask or use backend RPC verification.");
  }
  const provider = new ethers.BrowserProvider(window.ethereum);
  await provider.send("eth_requestAccounts", []);
  const signer = await provider.getSigner();
  const network = await provider.getNetwork();
  return {
    address: await signer.getAddress(),
    chainId: Number(network.chainId),
    networkName: network.name,
  };
}

export async function readContractDirectly({ rpcUrl, contractAddress, onChainId, expectedHash }) {
  if (!contractAddress || !onChainId) {
    throw new Error("Contract address and on-chain ID are required.");
  }
  const provider = window.ethereum
    ? new ethers.BrowserProvider(window.ethereum)
    : new ethers.JsonRpcProvider(rpcUrl || "http://127.0.0.1:8545");

  const contract = new ethers.Contract(contractAddress, CIVIC_LEDGER_READ_ABI, provider);
  const [total, integrityValid, record] = await Promise.all([
    contract.getTotalComplaints(),
    contract.verifyIntegrity(BigInt(onChainId), expectedHash),
    contract.getComplaint(BigInt(onChainId)),
  ]);

  return {
    totalComplaints: Number(total),
    integrityValid: Boolean(integrityValid),
    onChainHash: record.complaintHash,
    trackingCode: record.trackingCode,
    recordedBy: record.recordedBy,
  };
}
