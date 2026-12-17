const fs = require("fs");
const path = require("path");
const hre = require("hardhat");

async function main() {
  if (hre.network.name === "sepolia") {
    if (!process.env.SEPOLIA_RPC_URL || !process.env.DEPLOYER_PRIVATE_KEY) {
      throw new Error(
        "Sepolia deployment requires SEPOLIA_RPC_URL and DEPLOYER_PRIVATE_KEY to be set in .env."
      );
    }
  }

  const [deployer] = await hre.ethers.getSigners();
  console.log("Deploying CivicLedger with account:", deployer.address);

  const CivicLedger = await hre.ethers.getContractFactory("CivicLedger");
  const contract = await CivicLedger.deploy();
  await contract.waitForDeployment();

  const address = await contract.getAddress();
  const deployTx = contract.deploymentTransaction();
  const receipt = deployTx ? await deployTx.wait() : null;
  const network = await hre.ethers.provider.getNetwork();

  const artifact = await hre.artifacts.readArtifact("CivicLedger");

  const deploymentInfo = {
    contractName: "CivicLedger",
    address,
    chainId: Number(network.chainId),
    networkName: hre.network.name,
    deployer: deployer.address,
    txHash: deployTx ? deployTx.hash : null,
    blockNumber: receipt ? receipt.blockNumber : null,
    deployedAt: new Date().toISOString(),
    abi: artifact.abi,
  };

  const outPath = path.join(__dirname, "..", "deployment.json");
  fs.writeFileSync(outPath, JSON.stringify(deploymentInfo, null, 2));
  const netDir = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(netDir, { recursive: true });
  fs.writeFileSync(path.join(netDir, `${hre.network.name}.json`), JSON.stringify(deploymentInfo, null, 2));
  console.log(`CivicLedger deployed to ${address} (chainId=${deploymentInfo.chainId})`);
  console.log(`Deployment metadata written to ${outPath}`);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
