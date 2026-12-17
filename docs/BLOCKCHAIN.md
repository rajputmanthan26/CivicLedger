# CivicLedger Smart Contract & Blockchain Integration

## 1. Overview
CivicLedger anchors grievance integrity hashes and immutable lifecycle transitions onto an EVM-compatible smart contract ([`CivicLedger.sol`](file:///d:/classes%20websites/civicledger/blockchain/contracts/CivicLedger.sol)) built with Solidity `^0.8.20` and OpenZeppelin `AccessControl`.

## 2. Smart Contract Architecture
- **Roles (`AccessControl`)**:
  - `DEFAULT_ADMIN_ROLE`: Grants/revokes operator and auditor roles.
  - `OPERATOR_ROLE`: Authorized backend service / operator accounts able to call `registerComplaint(...)` and `updateStatus(...)`.
  - `AUDITOR_ROLE`: Authorized to trigger `escalateComplaint(...)`.
- **On-Chain State & Duplicate Prevention**:
  - Stores only non-PII fields: `complaintHash` (`bytes32`), `trackingCode`, `category`, `priority`, `status` (11-value `ComplaintStatus` enum), `createdAt`, `slaDeadline`, `upvoteCount`, and immutable `StatusTransition[]` audit logs.
  - Rejects duplicate registration for the same `trackingCode` or `complaintHash` (`DuplicateComplaintHash`).
- **Verification**:
  - `verifyIntegrity(onChainId, expectedHash)` returns `(bool valid, bytes32 storedHash, ComplaintStatus currentStatus, uint256 upvotes, address recorder)`.

## 3. Privacy-Preserving Hashing Schema (`clg-hash-v1`)
Implemented in [`compute_complaint_keccak_hash`](file:///d:/classes%20websites/civicledger/backend/app/security.py):
- Versioned canonical JSON payload (`schema_version = "clg-hash-v1"`, `sort_keys=True`, compact separators):
  - `tracking_code`, `title`, `description`, `category`, `city`, `ward_number`, and salted SHA-256 `citizen_ref`.
- **Never placed on-chain**: Citizen names, phone numbers, email addresses, home street addresses, or raw image binaries.

## 4. Reliable Transaction Outbox (`blockchain_transaction_outbox`)
- Implemented in [`outbox_service.py`](file:///d:/classes%20websites/civicledger/backend/app/services/outbox_service.py):
  - If MySQL/SQLite saves a complaint while RPC submission fails or times out, the grievance remains safely stored with `blockchain_status = "FAILED"`, the error is logged on the outbox row (`attempts`, `last_error`), admins are notified, and `/api/v1/blockchain/retry/{complaint_id}` or `/api/blockchain/outbox/{id}/retry` lets authorized staff retry submission once connectivity is restored.
  - Integrity verification endpoints strictly reject unconfirmed records (`400`) rather than fabricating proofs.

## 5. Hardhat Local Testing & Ethereum Sepolia Deployment
### Local Hardhat
```powershell
cd blockchain
npx hardhat compile
npx hardhat test
npx hardhat node --hostname 127.0.0.1 --port 8545
npx hardhat run scripts/deploy.js --network localhost
```

### Ethereum Sepolia Testnet
1. Set environment variables in root `.env`:
   - `SEPOLIA_RPC_URL=https://eth-sepolia.g.alchemy.com/v2/<KEY>`
   - `DEPLOYER_PRIVATE_KEY=<dedicated_low_value_test_wallet_key>`
   - `WEB3_RPC_URL=<same SEPOLIA_RPC_URL>`
2. Deploy with Hardhat:
```powershell
cd blockchain
npx hardhat run scripts/deploy.js --network sepolia
```
3. Transactions and contract links automatically resolve to `https://sepolia.etherscan.io/tx/<tx_hash>` in the UI and APIs when `chain_id == 11155111`.
