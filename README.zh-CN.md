# BoxLite for Orca · 本地开发，云端接续

[English](README.md) · 0.3.0 开发预览 · MIT · macOS（Apple Silicon）和 Linux（KVM）

**先在自己电脑上跑一个独立的 BoxLite microVM，再决定要不要上云。** 本地模式无需 BoxLite Cloud 账号或额度。插件免费，硬件、网络、模型订阅和第三方服务由使用者自行提供。一个本地工作区也可以一直留在本地。

本版在预览分支。已用 Git、OpenSSH 和模拟 BoxLite CLI 验证交接流程，尚待真实 Orca 桌面端、本地虚拟机和 BoxLite Cloud 联调。建议从不含敏感信息、可删除的公开项目开始。[当前社区版本 0.2.0](https://github.com/chloebian-cyber/orca-boxlite/releases/tag/v0.2.0) 只提供云端运行，助手和云机记录与本版分开。请勿同时加载两个版本，也不要用预览版管理旧工作区。旧版还有活跃工作区时，请先保留原环境，在单独的测试账户或电脑上试这版。

## 一、只用本地

1. 在电脑上安装 [BoxLite CLI](https://github.com/boxlite-ai/boxlite/blob/main/docs/reference/cli/README.md)、[Orca 桌面端](https://orca.dev/)、Python 3.10+、Git 和 OpenSSH。Linux 需要有权访问 `/dev/kvm`。请使用支持 `embedded` 和 `ssh --proxy` 的新版 CLI。
2. [下载预览分支 ZIP](https://github.com/chloebian-cyber/orca-boxlite/archive/refs/heads/preview/local-to-cloud.zip)，解压。在含 `orca-plugin.json` 的目录中打开本机终端，运行下面两行。

   ```sh
   python3 -I boxlite_orca.py install
   python3 -I boxlite_orca.py doctor
   ```

   这两步只检查工具和本地运行模式，不创建虚拟机。若需要预装 Codex 和 Claude Code，可改用 `install --agents both`，之后每台新虚拟机会通过 npm 安装。请在虚拟机里单独登录模型账号。
3. 在 Orca 的 **Settings → Plugins → ⋯ → Development folders** 选择解压目录，核对权限后启用。打开 **Settings → Experimental → Cloud VM**。这个开关也控制本地 VM 菜单。
4. 在 Orca 打开一个电脑上已克隆、有 GitHub 远端的仓库，选择本机存在的起始提交，填一个新分支名，选 **New workspace → Run on → BoxLite Local**。打开工作区终端，用 `git status -sb` 和 `git rev-parse HEAD` 检查结果。按提示核实 SSH 主机指纹。

本地模式从选定提交复制一份代码到本机虚拟机。不会同步电脑上未提交的修改，不会把宿主机目录直接挂进去。首次启动可能联网拉镜像。请在离开时手动暂停或删除本地工作区。

## 二、把本地成果接到云端

| 步骤 | 操作位置 | 结果 |
| --- | --- | --- |
| 提交 | Orca 的本地虚拟机终端 | 将想保留的修改提交到 Git，确认工作区干净 |
| 保存 | 电脑的插件目录 | 运行 `python3 -I boxlite_orca.py handoff`，在原仓库新增一个本机分支 |
| 授权 | 电脑的插件目录 | 审阅代码、登录 Cloud，复制助手输出的 `approve` 命令，授权一次 |
| 接续 | Orca 的原始项目 | 以新增分支为起点，新建工作区，选择 **BoxLite Cloud**，此时才开始产生云端用量 |

**保存。** 如果只有一台运行中的本地工作区，直接运行 handoff 即可。有多台时先运行 `python3 -I boxlite_orca.py list`，再运行 `python3 -I boxlite_orca.py handoff WORKSPACE_ID`，把最后一项换成第一列的完整 ID。助手把本地虚拟机里的新提交保存到本机原仓库的 `boxlite/handoff-…` 分支，不切换当前分支，不覆盖本机工作目录，不推送 GitHub。虚拟机里的未跟踪文件或未提交修改会阻止交接，Git 忽略的文件会留在原处。

**授权。** 检查完整提交里的已跟踪文件、作者和提交信息。误提交的密钥等敏感文件也会随代码上传。文件名提醒只能发现部分风险。确认有权分享后，前往 [BoxLite 控制台](https://app.boxlite.ai/) 查看测试账号、余额与[计费规则](https://boxlite.ai/pricing)。已有 app 上下文时可跳过登录。密钥只在本机 CLI 提示时输入。

```sh
boxlite --context app auth login --url https://api.boxlite.ai --method api-key
python3 -I boxlite_orca.py doctor --cloud
```

运行 handoff 输出的那条完整 `approve` 命令。它绑定原仓库、交接分支、完整提交和 Cloud 上下文名，30 分钟内只允许一次创建尝试。授权本身不会创建云机或上传代码。随时可用输出的 `cancel` 命令撤销未使用的授权，已保存的分支仍会保留。请勿在授权期间或使用工作区时更换同名上下文背后的账号、组织或空间。

**接续。** 回到电脑上的原始项目，选择刚才的交接分支为起始分支，给云端工作区取一个不同的新分支名。若找不到交接分支，请先刷新分支列表，确认打开的是原始项目。选 **Run on → BoxLite Cloud**。云端终端的 `git rev-parse HEAD` 应与 handoff 打印的提交完全一致。只传输该提交的文件树和提交元数据。磁盘、依赖缓存、内存、登录态、进程、模型会话及完整 Git 历史都不随此次交接迁移。请重新安装项目依赖、启动服务，原本地工作区仍保留。

## 三、费用与回收

- 默认申请一台 1 vCPU、2 GiB 内存、10 GiB 磁盘的 Node.js 22 环境。本地没有自动停机。标准云机默认空闲 60 分钟停机，停止后仍有存储费用。
- 暂停时保留磁盘，恢复后需要重启应用。删除工作区并销毁虚拟机会删除该 VM 内尚未保存的成果。先备份，再分别核对本地和 Cloud 的回收情况。卸载插件或撤销授权都不会自动关机。
- 默认关闭直接新建云机。若需要原有云端入口，登录后明确运行 `python3 -I boxlite_orca.py install --enable-cloud`。此后选 Cloud 可以直接产生费用。重新运行普通 install 可关闭该入口，已有工作区与单次授权仍需自行管理。
- 限 SHA-1 仓库，提交快照上限 80 MiB，不含子模块和 Git LFS 实体文件。更详细的私有项目授权、公开预览、故障恢复与测试说明见[英文文档](README.md#operations-and-recovery)。
