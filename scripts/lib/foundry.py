"""Thin wrapper over Foundry's `forge` and `cast` (standard library only; pattern from the author's Sekejap and Pelita
entries, MIT).

Every transaction is sent by `forge create` or `cast send` with a Foundry keystore. The key never passes through this
code: it is chosen with `--account <name>` (or `--keystore <path>`) and unlocked with `--password-file`, so it is not
in argv, logs or the repository. Foundry is called by absolute path because cron and non-interactive shells do not
load it into PATH.
"""

import json
import os
import subprocess
from decimal import Decimal
from pathlib import Path

WEI = Decimal(10) ** 18


class FoundryError(Exception):
    pass


def to_wei(amount):
    """'0.05' ether units -> integer wei. Rejects negatives and sub-wei precision."""
    wei = Decimal(str(amount)) * WEI
    if wei < 0 or wei != wei.to_integral_value():
        raise ValueError(f"bad amount: {amount}")
    return int(wei)


def auth_from_env(account="saraf", env=None):
    """Keystore flags. SARAF_KEYSTORE (a file) wins over SARAF_ACCOUNT (a name in ~/.foundry/keystores).
    The password file defaults to ~/.config/saraf/keystore.pass; when it is missing Foundry asks for the password."""
    env = os.environ if env is None else env
    home = env.get("HOME", str(Path.home()))
    if env.get("SARAF_KEYSTORE"):
        args = ["--keystore", env["SARAF_KEYSTORE"]]
    else:
        args = ["--account", env.get("SARAF_ACCOUNT", account)]
    pw = env.get("SARAF_PASSWORD_FILE", f"{home}/.config/saraf/keystore.pass")
    if pw and Path(pw).is_file():
        args += ["--password-file", pw]
    return args


def bin_dir(env=None):
    env = os.environ if env is None else env
    return Path(env.get("FOUNDRY_BIN", f"{env.get('HOME', str(Path.home()))}/.foundry/bin"))


def last_json(text):
    """forge/cast may print warnings before the JSON object; return the JSON part."""
    start = text.find("{")
    if start < 0:
        raise FoundryError(f"no JSON in output: {text[-200:]}")
    return text[start:]


class Foundry:
    def __init__(self, auth, bindir=None, cwd=None, run=None):
        self.auth = list(auth)
        self.bindir = Path(bindir) if bindir else bin_dir()
        self.cwd = cwd
        self._run = run or self._subprocess

    def _subprocess(self, argv):
        p = subprocess.run(argv, cwd=self.cwd, capture_output=True, text=True, timeout=600)
        if p.returncode != 0:
            # stderr from forge/cast never contains the key; keep only its last lines.
            tail = "\n".join((p.stderr or p.stdout).strip().splitlines()[-5:])
            raise FoundryError(f"{Path(argv[0]).name} {argv[1]} failed: {tail}")
        return p.stdout

    def cast(self, *args):
        return self._run([str(self.bindir / "cast"), *map(str, args)]).strip()

    def forge(self, *args):
        return self._run([str(self.bindir / "forge"), *map(str, args)]).strip()

    # Reads (no key).
    def chain_id(self, rpc):
        return int(self.cast("chain-id", "--rpc-url", rpc))

    def has_code(self, rpc, address):
        return bool(address) and self.cast("code", address, "--rpc-url", rpc) not in ("", "0x")

    def balance(self, rpc, address):
        return int(self.cast("balance", address, "--rpc-url", rpc))

    def nonce(self, rpc, address):
        return int(self.cast("nonce", address, "--rpc-url", rpc))

    def compute_address(self, deployer, nonce):
        """The address `deployer` creates at `nonce` (cast prints `Computed Address: 0x…`)."""
        return self.cast("compute-address", deployer, "--nonce", nonce).split()[-1]

    def call(self, rpc, to, sig, *args):
        """First return value of a view call, without cast's `[1e18]` annotation."""
        return self.cast("call", to, sig, *args, "--rpc-url", rpc).split()[0]

    def receipt_block(self, rpc, tx):
        return int(self.cast("receipt", tx, "blockNumber", "--rpc-url", rpc), 0)

    # Writes (keystore).
    def create(self, rpc, contract, args, value_wei=0):
        argv = ["create", contract, "--rpc-url", rpc, *self.auth, "--broadcast", "--json"]
        if value_wei:
            argv += ["--value", str(value_wei)]
        if args:
            argv += ["--constructor-args", *args]
        out = json.loads(last_json(self.forge(*argv)))
        return out["deployedTo"], out["transactionHash"]

    def send_receipt(self, rpc, to, sig=None, args=(), value_wei=0):
        """Sends one transaction and returns its receipt (dict, as `cast send --json` prints it). Reverts raise."""
        argv = ["send", to]
        if sig:
            argv += [sig, *map(str, args)]
        argv += ["--rpc-url", rpc, *self.auth, "--json"]
        if value_wei:
            argv += ["--value", str(value_wei)]
        receipt = json.loads(last_json(self.cast(*argv)))
        if receipt.get("status") not in ("0x1", 1, "1"):
            raise FoundryError(f"transaction reverted: {receipt.get('transactionHash')}")
        return receipt

    def send(self, rpc, to, sig=None, args=(), value_wei=0):
        return self.send_receipt(rpc, to, sig, args, value_wei)["transactionHash"]

    def address(self):
        return self.cast("wallet", "address", *self.auth)

    def verify(self, address, contract, chain_id, ctor_sig, args, verifier, verifier_url=None):
        # --watch: wait for the explorer's verdict, so "verified" in deployments/ means verified, not "submitted".
        argv = ["verify-contract", address, contract, "--chain-id", chain_id, "--verifier", verifier, "--watch"]
        if verifier_url:
            argv += ["--verifier-url", verifier_url]
        if ctor_sig:
            argv += ["--constructor-args", self.cast("abi-encode", ctor_sig, *args)]
        self.forge(*argv)
