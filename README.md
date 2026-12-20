# BoxLite Cloud for Orca

[中文安装说明](README.zh-CN.md) · Community beta 0.2.0 · macOS and Linux · MIT

Choose **BoxLite Cloud** under **Run on** when creating a workspace in Orca. Each new workspace asks BoxLite Cloud for a separate Linux microVM, checks out the commit and branch Orca requested, and returns an SSH connection. Try two branches on the same port without changing either app.

This is an independent community plugin. BoxLite Cloud usage is billed to your account. The plugin is free. It includes no cloud credits or model subscription. Test with a small, disposable public repository first.

**Before you start** — The plugin has passed static manifest checks and local tests with real Git and OpenSSH against a simulated BoxLite CLI. Live Orca and hosted BoxLite Cloud testing is pending. Back up your work before removing a workspace. Destroy deletes its remote disk, including unpushed changes.

## Install in three steps

1. Install [Orca Desktop](https://orca.dev/), [BoxLite CLI](https://docs.boxlite.ai/cloud/quickstart), Python 3.10+, Git and OpenSSH. Use the latest Orca with Cloud VM and provisioned-root recipe support. Your BoxLite CLI must support `ssh --proxy` and `ssh --configure`. Create an API key for a test account in the [BoxLite console](https://app.boxlite.ai/). Check your [usage limits and rates](https://boxlite.ai/pricing).
2. Unzip this release, open a terminal in the folder containing `orca-plugin.json` and run the following commands. Enter your BoxLite key only at the local CLI prompt. If you already have an authenticated Cloud context called `app`, skip the login line.

   ```sh
   boxlite --context app auth login --url https://api.boxlite.ai --method api-key
   python3 -I boxlite_orca.py install --agents both
   python3 -I boxlite_orca.py doctor
   ```

   Setup checks the CLI and saved login, then installs the helper in `~/.local/share/boxlite-orca`. It creates no VMs. The `both` setting installs the Codex and Claude Code CLIs via npm **inside each new VM**. Choose `--agents codex`, `--agents claude`, or omit the flag for a plain Node.js and Git environment. Sign into each agent inside the VM. Use only accounts you are authorized to use.
3. In Orca, open **Settings → Plugins → ⋯ → Development folders** and select the unzipped folder with `orca-plugin.json`. Review the recipe permissions, enable the plugin and turn on **Settings → Experimental → Cloud VM**. If you installed the plugin through the community catalog, use the same helper version and skip the development folder. Do not load both copies.

## First run

- Open a local clone of a public GitHub repository. Choose a published base commit and a new branch name, then **New workspace → Run on → BoxLite Cloud**. Creating a VM uses your Cloud balance. Check the SSH fingerprint shown by the setup process before trusting the host.
- Inside the new terminal, run `git status -sb` and `git rev-parse HEAD`. Check the selected branch and commit. Test connections on a second workspace if your account allows two running boxes.
- To see which boxes belong to the plugin, run `python3 -I boxlite_orca.py list` from the unpacked folder on your computer. The list is a local record. Check the Cloud console for actual running status and cost.
- **Suspend VM** stops processes and retains the disk. **Resume VM** reconnects to the same disk and checks the repo. Restart dev servers and background tasks yourself. **Destroy** deletes the box. Save changes elsewhere first. Verify deletion in the console.

### Optional public app link

Start a web app on `0.0.0.0:3000` in the VM. On your computer, replace LOCAL_ID with the first column from `list`. Anyone with the public link can reach the web app. Never expose private files, unlocked admin consoles or credentials.

```sh
python3 -I boxlite_orca.py preview LOCAL_ID 3000 --public
python3 -I boxlite_orca.py revoke LOCAL_ID 3000
```

The second command closes that link. Closing the preview does not stop the VM.

### Private or local repositories

By default the VM fetches a public GitHub URL without credentials. For a private or unpublished commit, authorize a specific **local folder** only after checking its contents and your data-sharing permissions.

```sh
python3 -I boxlite_orca.py allow-snapshot /absolute/path/to/project
```

New workspaces for that folder upload one committed Git tree and its commit metadata to your Cloud VM via SSH. This includes **all tracked files in the selected commit**, even committed secrets. No earlier history or uncommitted files are copied. The limit is 80 MiB of uncompressed Git objects. The checkout is shallow. Git LFS payloads, submodule content, SHA-256 repositories and Windows hosts are outside this beta. Git push requires separate authorization in the guest.

To disable future uploads use `python3 -I boxlite_orca.py deny-snapshot /absolute/path/to/project`. This does not erase prior copies. Remove the cloud VM separately when finished.

### Defaults and recovery

- Default VM request uses `node:22-bookworm`, 1 vCPU, 2 GiB RAM and 10 GiB disk. Inbound access is enabled for the SSH tunnel. Setup creates a unique host and client SSH key pair per VM. The client private key stays on your machine. The SSH host private key goes to the BoxLite SSH service. Keep the local helper directory private.
- Idle stop defaults to 60 minutes. Use `install --idle 120 --agents both` to change it for future VMs. An unattended job may be stopped even when it is still computing. Stopped disks incur charges. There is no timed deletion by default. See [BoxLite lifecycle](https://docs.boxlite.ai/cloud/box-lifecycle).
- Advanced users can run `install --checkpoint NAME` to inherit a prepared Cloud checkpoint's tools, network and lifecycle settings. It must support SSH, inbound access, Git, a writable /workspace, and have no existing /workspace/orca directory. Choose a clean checkpoint with no credentials or user data. Use a trusted source.
- If setup fails, run `doctor` and `boxlite --context app auth status`. Check quotas, agent installation and CLI version. Re-run install after moving Python or the BoxLite CLI. Do not switch the Cloud account behind a named context while it owns a workspace.
- If creation was interrupted, look for the exact random `orca-…` name in the console. The helper checks both the stored ID and box name before removal. If needed, use `python3 -I boxlite_orca.py remove LOCAL_ID --confirm CLOUD_NAME` **only for a disposable box you have verified**. For a resource already deleted in the console, `forget LOCAL_ID --confirm CLOUD_NAME` removes its local record and keys only.
- Before uninstalling, back up your changes and destroy all plugin VMs. Check the console. Then remove the plugin in Orca and the dedicated local helper folder. Deleting local files alone never cancels Cloud billing.
- The helper does not send usage analytics. BoxLite, GitHub, npm and your selected agents operate under their own terms. For bugs share OS and CLI versions plus the failing step. Redact API keys, private URLs and credentials.

## Development

Run `python3 -B -m unittest discover -s tests -v` offline. With Orca installed, run `orca plugin validate .` or `orca-ide plugin validate .` on Linux. See [Orca plugin publishing](https://orca.dev/docs/plugins/publish), [Cloud VMs](https://orca.dev/docs/ways-to-run) and [BoxLite Cloud SSH](https://docs.boxlite.ai/cloud/ssh).

[MIT license](LICENSE)
