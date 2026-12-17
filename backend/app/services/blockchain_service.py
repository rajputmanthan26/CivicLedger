import json
from pathlib import Path
from web3 import Web3

STATUS_TO_ENUM = {
    "submitted": 0,
    "under_review": 1,
    "verified": 2,
    "assigned": 3,
    "in_progress": 4,
    "resolved": 5,
    "citizen_confirmation": 6,
    "closed": 7,
    "rejected": 8,
    "reopened": 9,
    "escalated": 10,
}

ENUM_TO_STATUS = {v: k for k, v in STATUS_TO_ENUM.items()}

PRIORITY_TO_INT = {
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}


class BlockchainUnavailableError(RuntimeError):
    """Raised when the EVM JSON-RPC node or deployed CivicLedger contract is unavailable."""


class BlockchainService:
    """Real Web3.py interface to the deployed CivicLedger.sol smart contract."""

    def __init__(
        self,
        rpc_url: str,
        deployment_file: Path,
        contract_address_override: str = "",
        private_key: str = "",
        artifact_file: Path | None = None,
    ):
        self.rpc_url = rpc_url
        self.deployment_file = deployment_file
        self.contract_address_override = contract_address_override
        self.private_key = private_key
        self.artifact_file = artifact_file or (
            deployment_file.parent / "artifacts" / "contracts" / "CivicLedger.sol" / "CivicLedger.json"
        )
        self.bundled_abi_file = Path(__file__).resolve().with_name("civicledger_abi.json")
        self._w3: Web3 | None = None
        self._contract = None
        self._contract_address: str | None = None
        self._abi: list | None = None
        self._chain_id: int | None = None

    def _load_contract_metadata(self):
        abi = None
        address = self.contract_address_override or None

        if self.deployment_file.exists():
            data = json.loads(self.deployment_file.read_text(encoding="utf-8"))
            abi = data.get("abi")
            if not address:
                address = data.get("address")

        if not abi and self.artifact_file.exists():
            art = json.loads(self.artifact_file.read_text(encoding="utf-8"))
            abi = art.get("abi")

        if not abi and self.bundled_abi_file.exists():
            abi = json.loads(self.bundled_abi_file.read_text(encoding="utf-8"))

        return address, abi

    def _connect(self):
        w3 = Web3(Web3.HTTPProvider(self.rpc_url, request_kwargs={"timeout": 8}))
        if not w3.is_connected():
            raise BlockchainUnavailableError(
                f"EVM JSON-RPC node unreachable at {self.rpc_url}. "
                "Start the Hardhat local node (`npm run node` in blockchain/) and deploy (`npm run deploy:local`), "
                "or configure WEB3_RPC_URL."
            )

        address, abi = self._load_contract_metadata()
        if not address or not abi:
            raise BlockchainUnavailableError(
                "CivicLedger smart contract is not deployed yet. "
                "Run `npx hardhat run scripts/deploy.js --network localhost` in blockchain/."
            )

        checksum_addr = Web3.to_checksum_address(address)
        code = w3.eth.get_code(checksum_addr)
        if not code or code == b"\x00" or len(code) <= 2:
            raise BlockchainUnavailableError(
                f"No contract bytecode found at {checksum_addr} on {self.rpc_url}. "
                "Re-run deployment (`npm run deploy:local`) after starting the node."
            )

        self._w3 = w3
        self._contract_address = checksum_addr
        self._abi = abi
        self._chain_id = int(w3.eth.chain_id)
        self._contract = w3.eth.contract(address=checksum_addr, abi=abi)
        return w3, self._contract

    def _send_tx(self, fn_call):
        w3, _ = self._connect()
        if self.private_key:
            acct = w3.eth.account.from_key(self.private_key)
            nonce = w3.eth.get_transaction_count(acct.address)
            tx = fn_call.build_transaction(
                {
                    "from": acct.address,
                    "nonce": nonce,
                    "chainId": self._chain_id,
                    "gas": 1_500_000,
                    "gasPrice": w3.eth.gas_price,
                }
            )
            signed = w3.eth.account.sign_transaction(tx, self.private_key)
            tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
        else:
            accounts = w3.eth.accounts
            if not accounts:
                raise BlockchainUnavailableError(
                    "No unlocked signer accounts on RPC node and DEPLOYER_PRIVATE_KEY is unset."
                )
            tx_hash = fn_call.transact({"from": accounts[0], "gas": 1_500_000})

        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)
        if receipt["status"] != 1:
            raise RuntimeError(f"On-chain transaction reverted: {tx_hash.hex()}")
        return w3, receipt

    def get_status(self) -> dict:
        try:
            w3, contract = self._connect()
            total = int(contract.functions.getTotalComplaints().call())
            block_num = int(w3.eth.block_number)
            return {
                "connected": True,
                "setup_required": False,
                "rpc_url": self.rpc_url,
                "chain_id": self._chain_id,
                "block_number": block_num,
                "contract_address": self._contract_address,
                "total_on_chain_complaints": total,
                "signer_mode": "private_key" if self.private_key else "unlocked_rpc_account",
                "message": f"Connected to EVM chainId={self._chain_id} at block #{block_num}.",
            }
        except Exception as exc:
            return {
                "connected": False,
                "setup_required": True,
                "rpc_url": self.rpc_url,
                "chain_id": None,
                "block_number": None,
                "contract_address": self.contract_address_override or None,
                "total_on_chain_complaints": 0,
                "message": str(exc),
            }

    def register_complaint(
        self,
        complaint_hash_hex: str,
        tracking_code: str,
        category: str,
        priority: str,
        evidence_digest: str,
        sla_deadline_ts: int,
    ) -> dict:
        _, contract = self._connect()
        hash_bytes = Web3.to_bytes(hexstr=complaint_hash_hex)
        pri_int = PRIORITY_TO_INT.get(priority, 2)

        w3, receipt = self._send_tx(
            contract.functions.registerComplaint(
                hash_bytes,
                tracking_code,
                category,
                pri_int,
                evidence_digest or "",
                int(sla_deadline_ts),
            )
        )

        events = contract.events.ComplaintRegistered().process_receipt(receipt)
        on_chain_id = int(events[0]["args"]["onChainId"]) if events else int(
            contract.functions.trackingCodeToId(tracking_code).call()
        )

        return {
            "on_chain_id": on_chain_id,
            "tx_hash": Web3.to_hex(receipt["transactionHash"]),
            "block_number": int(receipt["blockNumber"]),
            "gas_used": int(receipt["gasUsed"]),
            "contract_address": self._contract_address,
            "chain_id": self._chain_id,
        }

    def update_status(
        self,
        on_chain_id: int,
        new_status: str,
        remark_digest: str,
        resolution_evidence_digest: str = "",
    ) -> dict:
        _, contract = self._connect()
        status_enum = STATUS_TO_ENUM.get(new_status)
        if status_enum is None:
            raise ValueError(f"Unsupported on-chain status: {new_status}")

        _, receipt = self._send_tx(
            contract.functions.updateStatus(
                int(on_chain_id),
                status_enum,
                remark_digest,
                resolution_evidence_digest or "",
            )
        )
        return {
            "tx_hash": Web3.to_hex(receipt["transactionHash"]),
            "block_number": int(receipt["blockNumber"]),
            "gas_used": int(receipt["gasUsed"]),
            "contract_address": self._contract_address,
            "chain_id": self._chain_id,
        }

    def upvote_complaint(self, on_chain_id: int, citizen_hash_hex: str) -> dict:
        _, contract = self._connect()
        citizen_bytes = Web3.to_bytes(hexstr=citizen_hash_hex)
        _, receipt = self._send_tx(
            contract.functions.upvoteComplaint(int(on_chain_id), citizen_bytes)
        )
        return {
            "tx_hash": Web3.to_hex(receipt["transactionHash"]),
            "block_number": int(receipt["blockNumber"]),
            "gas_used": int(receipt["gasUsed"]),
            "contract_address": self._contract_address,
            "chain_id": self._chain_id,
        }

    def escalate_complaint(self, on_chain_id: int, reason_digest: str) -> dict:
        _, contract = self._connect()
        _, receipt = self._send_tx(
            contract.functions.escalateComplaint(int(on_chain_id), reason_digest)
        )
        return {
            "tx_hash": Web3.to_hex(receipt["transactionHash"]),
            "block_number": int(receipt["blockNumber"]),
            "gas_used": int(receipt["gasUsed"]),
            "contract_address": self._contract_address,
            "chain_id": self._chain_id,
        }

    def verify_complaint(self, on_chain_id: int, expected_hash_hex: str) -> dict:
        _, contract = self._connect()
        expected_bytes = Web3.to_bytes(hexstr=expected_hash_hex)
        hash_matches = bool(contract.functions.verifyIntegrity(int(on_chain_id), expected_bytes).call())
        record = contract.functions.getComplaint(int(on_chain_id)).call()
        trail_raw = contract.functions.getAuditTrail(int(on_chain_id)).call()

        on_chain_trail = [
            {
                "status": ENUM_TO_STATUS.get(int(entry[0]), str(entry[0])),
                "remark_digest": entry[1],
                "evidence_digest": entry[2],
                "actor": entry[3],
                "timestamp": int(entry[4]),
            }
            for entry in trail_raw
        ]

        return {
            "verified": hash_matches,
            "on_chain_id": int(record[0]),
            "on_chain_hash": Web3.to_hex(record[1]),
            "expected_hash": expected_hash_hex,
            "tracking_code": record[2],
            "category": record[3],
            "priority": int(record[4]),
            "evidence_digest": record[5],
            "created_at": int(record[6]),
            "sla_deadline": int(record[7]),
            "updated_at": int(record[8]),
            "on_chain_status": ENUM_TO_STATUS.get(int(record[9]), str(record[9])),
            "on_chain_upvotes": int(record[10]),
            "escalated": bool(record[11]),
            "recorded_by": record[12],
            "contract_address": self._contract_address,
            "chain_id": self._chain_id,
            "audit_trail": on_chain_trail,
        }
