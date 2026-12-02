# Back up and restore

![A process line beside a glass safe that holds a ghost copy of the line](../images/headers/how-to-back-up-and-restore.webp)

This guide answers one question. How do I save my workspace so I can get it back after a disk fails or a mistake?

## What this does

`twinflow admin backup` packs the workspace into one zip file. `twinflow admin restore` unpacks that file into a new folder. `twinflow admin signing-key new` makes the key that signs the planning profile. Keep it with your backups.

## Before you start

- You run the service. The workspace is the folder you gave it with `--workspace-root`. Here it is `.twinflow-workspace`. It holds `workspace.sqlite3`.
- You can stop the service. A backup needs the workspace to be at rest.
- These commands work on files. They do not talk to a running server.

## Steps

1. Stop the service. Then pack the workspace. The archive must be outside the workspace folder.

   ```bash
   twinflow admin backup --workspace .twinflow-workspace --out backup.zip
   ```

   You will see (the number and the hash change with your data):

   ```
   {"files": {"workspace.sqlite3": {"sha256": "e332e0931dfd6d725b2a245e45b8cf1cd88e98aab664d365de57cde747e00e11", "size": 28672}}, "schema_version": 1}
   ```

   The archive holds `manifest.json` and one entry for each file: the databases and the artifacts. The manifest lists the SHA-256 hash and size of each file. Restore checks every one of them.

2. Restore into a folder that does not exist, or is empty.

   ```bash
   twinflow admin restore --workspace restored-workspace backup.zip
   ```

   You will see the same manifest again. The folder `restored-workspace` now holds `workspace.sqlite3`. Point the service at it with `--workspace-root restored-workspace`.

3. Make a signing key. Make it outside the workspace folder, and keep a copy with your backups.

   ```bash
   twinflow admin signing-key new --out service.key
   ```

   You will see only the key ID:

   ```
   be6fa1b0801c9e63
   ```

   The file has mode 0600. The key text never shows on the screen. Tell the service where it is with `export TWINFLOW_SIGNING_KEY_FILE=service.key`.

## What you get

A zip you can copy anywhere, and a way to put it back. A restore is all or nothing. It checks the archive in a staging folder, and only then moves it into place.

## If something goes wrong

- **"Workspace is active; stop the service before backup"**: another process owns the workspace. Stop the service and run it again.
- **"Backup output must be outside the source workspace"**: put `--out` in another folder.
- **"Restore target must not exist or must be empty"**: restore never writes over a workspace. Pick a new folder name, or move the old one aside.
- **"Invalid backup archive: ..."**: the zip is damaged or edited. Restore refuses it, and the target folder is not made.
- **"refusing to overwrite an existing file"**: `signing-key new` never replaces a key. Pick a new `--out`.
- **Lost key**: the signed planning profile no longer verifies. Make a new key, restart, and put the profile again. See the [agent guide](../enterprise/AGENT-GUIDE.md#signing-key).

## Next

[Connect an agent](connect-an-agent.md) makes tokens for callers. The full admin command list is in the [CLI reference](../cli.md).
