#!/usr/bin/env python3
import os
import sys
import time
import socket
import struct
import zipfile
import shutil
import logging
import argparse
import threading
import subprocess
from datetime import datetime
from pathlib import Path

import yaml
import schedule


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def setup_logging(log_file: str = "backup_service.log") -> logging.Logger:
    logger = logging.getLogger("mc_backup")
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s  [%(levelname)-8s]  %(message)s", "%Y-%m-%d %H:%M:%S")

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)

    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    if hasattr(ch.stream, "reconfigure"):
        ch.stream.reconfigure(errors="backslashreplace")

    logger.addHandler(fh)
    logger.addHandler(ch)
    return logger


logger = setup_logging()


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def load_config(path: str = "config.yaml") -> dict:
    with open(path, "r") as f:
        cfg = yaml.safe_load(f)

    if "external_drive_path" not in cfg:
        raise ValueError("config.yaml is missing required key: 'external_drive_path'")

    for srv in cfg.get("servers", []):
        for key in (
            "name", "type", "server_src_path", "world_path",
            "rcon_host", "rcon_port", "rcon_password",
            "prefix", "start_command",
        ):
            if key not in srv:
                raise ValueError(
                    f"Server '{srv.get('name', '?')}' is missing required config key: '{key}'"
                )

    return cfg


# ---------------------------------------------------------------------------
# RCON client
# ---------------------------------------------------------------------------

class RCONError(Exception):
    pass


class RCONClient:
    """Minimal Source RCON protocol client"""

    SERVERDATA_AUTH        = 3
    SERVERDATA_EXECCOMMAND = 2

    def __init__(self, host: str, port: int, password: str, timeout: float = 10.0):
        self.host     = host
        self.port     = port
        self.password = password
        self.timeout  = timeout
        self._sock    = None
        self._req_id  = 0

    def __enter__(self):
        self._connect()
        return self

    def __exit__(self, *_):
        self._close()

    def _connect(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.settimeout(self.timeout)
        self._sock.connect((self.host, self.port))
        self._authenticate()

    def _close(self):
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None

    def _send(self, ptype: int, body: str) -> int:
        self._req_id += 1
        rid    = self._req_id
        body_b = body.encode("utf-8")
        size   = 4 + 4 + len(body_b) + 2
        data   = struct.pack("<iii", size, rid, ptype) + body_b + b"\x00\x00"
        self._sock.sendall(data)
        return rid

    def _recv(self) -> tuple:
        raw_size = self._recv_exact(4)
        size     = struct.unpack("<i", raw_size)[0]
        data     = self._recv_exact(size)
        rid      = struct.unpack("<i", data[0:4])[0]
        ptype    = struct.unpack("<i", data[4:8])[0]
        body     = data[8:-2].decode("utf-8", errors="replace")
        return rid, ptype, body

    def _recv_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise RCONError("Connection closed unexpectedly while reading")
            buf += chunk
        return buf

    def _authenticate(self):
        rid = self._send(self.SERVERDATA_AUTH, self.password)
        resp_rid, _, _ = self._recv()
        if resp_rid != rid:          # some servers send an empty packet first
            resp_rid, _, _ = self._recv()
        if resp_rid == -1:
            raise RCONError("RCON authentication failed!")

    def command(self, cmd: str) -> str:
        self._send(self.SERVERDATA_EXECCOMMAND, cmd)
        _, _, body = self._recv()
        return body


# ---------------------------------------------------------------------------
# Server stop / start
# ---------------------------------------------------------------------------

def rcon_stop(server: dict) -> bool:
    name = server["name"]
    try:
        with RCONClient(
            server["rcon_host"],
            int(server["rcon_port"]),
            server["rcon_password"],
            timeout=float(server.get("rcon_timeout", 10)),
        ) as rcon:
            resp = rcon.command("stop")
            logger.info(f"[{name}] RCON stop delivered. Server replied: {resp!r}")
        return True
    except RCONError as e:
        logger.error(f"[{name}] RCON error: {e}")
    except (ConnectionRefusedError, OSError) as e:
        logger.error(f"[{name}] RCON connection failed: {e}")
    return False


def start_server(server: dict):
    name = server["name"]
    cmd  = server["start_command"]
    cwd  = server["server_src_path"]

    logger.info(f"[{name}] Starting server: {cmd}")
    try:
        subprocess.Popen(
            cmd,
            shell=True,
            cwd=cwd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        logger.info(f"[{name}] Start command issued")
    except Exception as e:
        logger.error(f"[{name}] Failed to launch start command: {e}")


# ---------------------------------------------------------------------------
# Zip helpers
# ---------------------------------------------------------------------------

def add_dir_flat(zf: zipfile.ZipFile, src: Path, arc_prefix: Path = Path(".")):
    for item in src.rglob("*"):
        if item.is_file():
            rel      = item.relative_to(src)
            arcname  = arc_prefix / rel if str(arc_prefix) != "." else rel
            zf.write(item, arcname)


def create_zip_flat(world_path: Path, dest: Path):
    """
    Zip the contents of world_path directly into destination
    Used for ALL regular backups (Java and Bedrock)
    """
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        add_dir_flat(zf, world_path)


def create_bedrock_mcworld(world_path: Path, dest: Path, server_src: Path):
    pack_pairs = [
        (server_src / "development_resource_packs", Path("resource_packs")),
        (server_src / "development_behavior_packs", Path("behavior_packs")),
    ]

    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        add_dir_flat(zf, world_path)

        for src_dir, arc_name in pack_pairs:
            if not src_dir.exists():
                logger.debug(f"  [bedrock] {src_dir.name} not found in server root, skipping")
                continue
            add_dir_flat(zf, src_dir, arc_prefix=arc_name)
            logger.info(f"  [bedrock] {src_dir.name}/ → {arc_name}/")


# ---------------------------------------------------------------------------
# Backups
# ---------------------------------------------------------------------------

def make_regular_backup(server: dict) -> Path:
    timestamp  = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    world_path = Path(server["world_path"])
    backup_dir = Path(server["server_src_path"]) / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)

    dest = backup_dir / f"{server['name']}_{timestamp}.zip"
    create_zip_flat(world_path, dest)

    size_mb = dest.stat().st_size / (1024 * 1024)
    logger.info(f"[{server['name']}] Backup written → {dest.name}  ({size_mb:.1f} MB)")
    return dest

def prune_old_backups(server: dict, keep: int = 10):
    backup_dir = Path(server["server_src_path"]) / "backups"
    if not backup_dir.exists():
        return

    files = sorted(
        [f for f in backup_dir.iterdir() if f.suffix == ".zip"],
        key=lambda f: f.stat().st_mtime,
        reverse=True,
    )
    for old in files[keep:]:
        old.unlink()
        logger.info(f"[{server['name']}] Pruned old backup: {old.name}")


# ---------------------------------------------------------------------------
# Monthly archival
# ---------------------------------------------------------------------------

def monthly_archive(server: dict, latest_backup: Path, now: datetime, external_root: Path):
    if not external_root.exists():
        logger.error(
            f"[{server['name']}] External drive not found at {external_root} "
            "— skipping monthly archive"
        )
        return

    # Each server gets its own subdirectory
    server_archive_dir = external_root / server["name"]
    server_archive_dir.mkdir(parents=True, exist_ok=True)

    date_str    = now.strftime("%m-%d-%y")
    server_type = server.get("type", "java").lower()

    if server_type == "bedrock":
        filename = f"{server['prefix']}_{date_str}.mcworld"
        dest     = server_archive_dir / filename
        create_bedrock_mcworld(Path(server["world_path"]), dest, Path(server["server_src_path"]))
    else:
        filename = f"{server['prefix']}_{date_str}.zip"
        dest     = server_archive_dir / filename
        shutil.copy2(latest_backup, dest)

    logger.info(f"[{server['name']}] Monthly archive → {dest}")


# ---------------------------------------------------------------------------
# Main function
# ---------------------------------------------------------------------------

def backup_server(server: dict, cfg: dict):
    name      = server["name"]
    keep      = cfg.get("keep_backups", 10)
    stop_wait = int(server.get("stop_wait_seconds", 60))
    now       = datetime.now()

    logger.info(f"[{name}] -- Starting backup -----------------------------")

    # 1. Stop the server via RCON
    stopped = rcon_stop(server)
    if not stopped:
        logger.warning(f"[{name}] Stop command could not be delivered! Proceeding anyway...") # Proceed as we cannot detect bedrock shutdown

    # 2. Wait for server to shut down fully
    logger.info(f"[{name}] Waiting {stop_wait}s for shutdown to complete…")
    time.sleep(stop_wait)

    # 3. Create regular backup
    backup_file  = None
    backup_error = False
    try:
        backup_file = make_regular_backup(server)
    except Exception as e:
        logger.error(f"[{name}] Backup creation failed: {e}", exc_info=True)
        backup_error = True

    # 4. Prune old backups
    try:
        prune_old_backups(server, keep)
    except Exception as e:
        logger.warning(f"[{name}] Pruning failed: {e}")

    # 5. Monthly archival copy on the 1st of each month
    if not backup_error and now.day == 1:
        try:
            monthly_archive(server, backup_file, now, Path(cfg["external_drive_path"]))
        except Exception as e:
            logger.error(f"[{name}] Monthly archive failed: {e}", exc_info=True)

    # 6. Restart the server — always attempted, even if backup had issues
    start_server(server)

    logger.info(f"[{name}] -- Done ----------------------------------------")


# ---------------------------------------------------------------------------
# Scheduled job
# ---------------------------------------------------------------------------

backup_lock = threading.Lock()


def trigger_backup(config_path: str = "config.yaml"):
    """Run a backup pass if one isn't already in progress; otherwise skip"""
    if not backup_lock.acquire(blocking=False):
        logger.warning("A backup is already in progress!")
        return
    try:
        run_all_backups(config_path)
    finally:
        backup_lock.release()


def run_all_backups(config_path: str = "config.yaml"):
    logger.info("=== Backup starting =======================================")
    try:
        cfg = load_config(config_path)
    except Exception as e:
        logger.error(f"Failed to load config: {e}")
        return

    for server in cfg.get("servers", []):
        try:
            backup_server(server, cfg)
        except Exception as e:
            logger.error(f"[{server.get('name', '?')}] Unhandled error: {e}", exc_info=True)
            try:
                start_server(server)
            except Exception:
                pass

    logger.info("=== Backup complete =======================================")


# ---------------------------------------------------------------------------
# Console command listener
# ---------------------------------------------------------------------------

def stdin_listener(config_path: str = "config.yaml"):
    """
    Reads commands from stdin in a background thread
    """
    logger.info("Listener initialized")
    for line in sys.stdin:
        cmd = line.strip().lower()
        if not cmd:
            continue
        if cmd == "backup":
            logger.info("Manual backup triggered")
            threading.Thread(
                target=trigger_backup, args=(config_path,), daemon=True
            ).start()
        elif cmd in ("quit", "exit"):
            logger.info("Exit command received — shutting down")
            os._exit(0)
        else:
            logger.info(f"Unrecognized command: {cmd!r} (try 'backup' or 'exit')")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Minecraft/Hytale Backup Service")
    parser.add_argument("--config",   default="config.yaml", help="Path to config.yaml")
    parser.add_argument("--schedule", default="04:00",       help="Daily backup time HH:MM (default 04:00)")
    args = parser.parse_args()

    logger.info(f"Minecraft Backup Service started. Daily backups scheduled at {args.schedule}.")
    schedule.every().day.at(args.schedule).do(trigger_backup, config_path=args.config)

    threading.Thread(target=stdin_listener, args=(args.config,), daemon=True).start()

    while True:
        schedule.run_pending()
        time.sleep(30)


if __name__ == "__main__":
    main()