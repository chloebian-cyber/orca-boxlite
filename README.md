# BoxLite for Orca

[中文安装说明](README.zh-CN.md) · [Download preview ZIP](https://github.com/chloebian-cyber/orca-boxlite/archive/refs/heads/preview/local-to-cloud.zip) · [Community release 0.2.0](https://github.com/chloebian-cyber/orca-boxlite/releases/tag/v0.2.0) · MIT

**Start on your computer. Continue a Git commit on BoxLite Cloud when you need more capacity.** Each Orca workspace gets its own Linux microVM. Local uses the open-source [BoxLite runtime](https://github.com/boxlite-ai/boxlite) on your hardware and requires no Cloud account. Cloud usage is billable. Bring your own model accounts.

This branch is a **0.3.0 development preview**. Local tests used real Git and OpenSSH with a simulated BoxLite CLI. Live validation with Orca Desktop, hardware virtualization and hosted Cloud is pending. Start with a disposable project containing no secrets. The catalog version is Cloud-only. Use a separate test setup if you have active v0.2 workspaces. Both versions have the same plugin ID and separate helper state. Do not load them together or use v0.3 to manage older workspaces.

## Start locally

1. Use Apple Silicon macOS or Linux with read/write access to KVM. Install [Orca Desktop](https://orca.dev/), a recent [BoxLite CLI](https://github.com/boxlite-ai/boxlite/blob/main/docs/reference/cli/README.md) with built-in `embedded` and `ssh --proxy`, Python 3.10+, Git and OpenSSH.
2. Unzip the preview. From the folder containing `orca-plugin.json`, run these commands **on your computer**.

   ```sh
   python3 -I boxlite_orca.py install
   python3 -I boxlite_orca.py doctor
   ```

   Install and doctor check the local CLI without provisioning a VM. Optional flags `--agents codex`, `--agents claude` or `--agents both` install your choice of agent CLIs via npm inside each new VM. Sign in to each agent separately.
3. In Orca, open **Settings → Plugins → ⋯ → Development folders**, select the extracted folder, review the commands and enable the plugin. Enable **Settings → Experimental → Cloud VM** to see the VM choices.
4. Open a local clone with a GitHub remote so Orca can identify the project. Select a base commit present on your computer, enter a new branch name, and choose **New workspace → Run on → BoxLite Local**. Check the SSH fingerprint against the setup message. Run `git status -sb` and `git rev-parse HEAD` inside the workspace.

Local uses a separate BoxLite home and an explicit embedded context. A missing local runtime never triggers automatic Cloud fallback. The guest gets a shallow copy of one committed tree. Uncommitted host work stays on your computer. Local VMs may access the network, including for image and package downloads. Stop local VMs manually.

## Continue on Cloud

| Step | Where | What happens |
| --- | --- | --- |
| 1. Commit | Local VM terminal | Commit the changes you intend to keep. Resolve uncommitted or untracked files. Ignored files stay behind. |
| 2. Save | Host, plugin folder | Run `python3 -I boxlite_orca.py handoff`. A new host branch preserves the Local VM commits. No push, merge or Cloud upload. |
| 3. Review | Host | Review the full tracked tree and tip commit metadata. Sign in to Cloud. Run the generated approval command only if the data and charges are acceptable. |
| 4. Launch | Original host project in Orca | Choose the new handoff branch as the base and a different new branch name. Select **Run on → BoxLite Cloud**. This is the billable step. |

If there are several local workspaces, run `python3 -I boxlite_orca.py list`, then `python3 -I boxlite_orca.py handoff WORKSPACE_ID` using the first column. Handoff imports the local guest commits since the original base into a new host branch named `boxlite/handoff-…`. It leaves your current branch, index and files in place. The original checkout must still exist at its original location. The new branch stays local unless you push it yourself.

Before approval, verify the [Cloud account](https://app.boxlite.ai/), [rates](https://boxlite.ai/pricing) and project permissions. Tracked secrets, even unchanged ones, travel with the selected tree. Filename hints cannot detect every secret. Enter your API key only at the local CLI prompt. If already signed into the app context, skip login.

```sh
boxlite --context app auth login --url https://api.boxlite.ai --method api-key
python3 -I boxlite_orca.py doctor --cloud
```

Use the exact `approve` line printed by handoff. It authorizes one Cloud create attempt for this branch, repository, full commit and context name for 30 minutes. Approval itself neither provisions nor uploads. The printed `cancel` command revokes an unused permission while retaining the local branch. The context name is not a unique account identifier. Do not switch the account, organization or space behind a configured context while using it.

Refresh the host project if Orca does not show the branch. Use the original host repo, not the VM checkout. Confirm that `git rev-parse HEAD` inside Cloud matches the printed commit. Only the tip commit and its tracked files are copied over SSH. The Local VM remains yours. Reinstall dependencies and restart processes. There is no live disk, memory, login, agent session or full history migration. A failed create can consume the permission. Inspect your resources before repeating handoff.

## Operations and recovery

- Both targets request Node.js 22 on Debian, 1 vCPU, 2 GiB RAM and 10 GiB disk by default. SSH uses per-instance client and host keys and a CLI proxy. The client private key stays on your computer. The host private key is supplied to the VM SSH service. Local boxes use a private runtime home under `~/.local/share/boxlite-orca-v3/runtime`. The helper stores local state and keys in `~/.local/share/boxlite-orca-v3`. Never share this folder.
- Inspect local inventory with `boxlite --home "$HOME/.local/share/boxlite-orca-v3/runtime" --context embedded list -a`. Inspect actual Cloud resources in the console. The helper's list reports local records only. Standard Cloud boxes request idle stop after 60 minutes by default. You can adjust this with `install --idle 120`. Idle detection can interrupt long jobs. Stopped Cloud disks still incur storage charges. Local uses no Cloud idle timer.
- Suspend retains the disk. Resume reconnects to the same disk. Restart development servers and jobs manually. Back up your work before destroying a workspace. Destroy deletes that VM including unpushed files. Uninstalling the plugin does not stop VMs or Cloud billing. Verify cleanup before removing the helper directory.
- In case of interrupted creation, check the recorded random box name in the correct context. The helper verifies the returned name and stored ID before removal. For a verified disposable box, run `python3 -I boxlite_orca.py remove WORKSPACE_ID --confirm BOX_NAME`. Only if already removed, use `forget WORKSPACE_ID --confirm BOX_NAME` to discard local keys and records.
- Snapshots support SHA-1 repos and at most 80 MiB of uncompressed Git objects. Guest-to-host packs are also capped at 80 MiB. Git LFS payloads, submodule contents and Windows hosts are outside this preview. A host GitHub remote is recommended for Orca project identity. Git push from a guest needs separate authorization.
- Direct Cloud starts are off by default. To enable new paid Cloud workspaces without a handoff, sign in first and explicitly run `python3 -I boxlite_orca.py install --enable-cloud`. Run ordinary install again to disable direct starts. Previously approved handoffs, existing VMs and folder grants are independent. Direct mode normally fetches public GitHub commits. Opt in to repeated uploads of any selected committed tree in a trusted folder with `allow-snapshot /absolute/path`. Use `deny-snapshot /absolute/path` to revoke this folder grant. This does not cancel handoffs or remove prior copies.
- Advanced direct starts support `install --enable-cloud --checkpoint NAME` for a trusted, credential-free Cloud checkpoint prepared with Git, writable /workspace, no /workspace/orca directory, SSH and inbound access. The checkpoint controls lifecycle settings. Reinstall without a checkpoint before a handoff.
- Optional Cloud preview links are public. Start a test server on `0.0.0.0:3000` in the guest, then run `python3 -I boxlite_orca.py preview WORKSPACE_ID 3000 --public` on your computer. Anyone with the link can reach the app. Never expose credentials, confidential material or unlocked admin surfaces. Use `python3 -I boxlite_orca.py revoke WORKSPACE_ID 3000` to close it. Closing a link leaves the VM running.
- No usage analytics are sent by the helper. Keep credentials, private URLs and keys out of issue reports.

## Verification

```sh
python3 -B -m unittest discover -s tests -v
python3 -B tests/integration.py
```

The second command needs a non-root Linux user with local OpenSSH client and server binaries and Git. It uses temporary keys, a disposable HOME, stdio-only SSH and a fake BoxLite CLI. It does not use Cloud credits. On a machine with Orca installed, also run `orca plugin validate .` or `orca-ide plugin validate .` on Linux.

For a live smoke test, commit a file in Local, note its commit, run handoff, verify the host branch without switching to it, then approve a disposable Cloud run only if authorized. Check the file and commit on Cloud, suspend and resume, destroy Cloud, and verify the Local VM still has the file before cleaning it up. Confirm the final Cloud bill and both inventories.

[Orca workspaces](https://orca.dev/docs/ways-to-run) · [BoxLite CLI](https://github.com/boxlite-ai/boxlite/blob/main/docs/reference/cli/README.md) · [MIT license](LICENSE)
