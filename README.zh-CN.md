# BoxLite Cloud for Orca 中文安装说明

社区测试版 0.2.0 · macOS 和 Linux · [English](README.md)

在 Orca 新建工作区时选择 **Run on → BoxLite Cloud**。每个新工作区申请独立的云端 microVM，按 Orca 选定的提交和分支准备项目，再通过 SSH 连接。两份应用可以同时使用 3000 端口。

**先拿一个可丢弃的公开项目试。** 插件免费，创建和运行云机需付费，停止后仍收磁盘费。不赠送云端或模型额度。已通过本地 Git、OpenSSH 和模拟云端流程测试，尚待真实 Orca 与 BoxLite Cloud 联调。删除工作区时，销毁操作会删除远端磁盘和未推送的改动，请提前备份。

## 三步安装

1. 安装最新版 [Orca 桌面端](https://orca.dev/)、[BoxLite CLI](https://docs.boxlite.ai/cloud/quickstart)、Python 3.10 或更高版本、Git、OpenSSH。Orca 要支持 Cloud VM 的 provisioned-root，BoxLite CLI 需要支持 `ssh --configure` 和 `ssh --proxy`。先到 [BoxLite 控制台](https://app.boxlite.ai/) 确认测试账户、额度和[费用](https://boxlite.ai/pricing)。
2. 解压 ZIP，在有 `orca-plugin.json` 的文件夹打开终端。逐行运行以下命令。第一行会提示输入自己的 Cloud API Key，仅在本机终端输入。已登录 app 上下文可以跳过第一行。

   ```sh
   boxlite --context app auth login --url https://api.boxlite.ai --method api-key
   python3 -I boxlite_orca.py install --agents both
   python3 -I boxlite_orca.py doctor
   ```

   完成安装和检查不会创建云机。选 both 会在后续每台新云机中通过 npm 安装 Claude Code 和 Codex。可改为 codex 或 claude，只装一个。去掉 `--agents both` 就只准备基础开发环境。模型账号由用户在各自云机上单独登录。
3. 打开 **Settings → Plugins → ⋯ → Development folders**，选择含有 `orca-plugin.json` 的解压目录，核对权限并启用。然后打开 **Settings → Experimental → Cloud VM**。若已从插件市场安装同一版本，只需安装本地助手并打开 Cloud VM，避免重复加载两份插件。

## 第一次使用

打开本机克隆的 GitHub 公开仓库，选一个已推送的提交，新建分支，点击 **New workspace → Run on → BoxLite Cloud**。从此步开始消耗云端用量。核对首次连接时的 SSH 主机指纹。连上后运行 `git status -sb` 和 `git rev-parse HEAD` 检查分支与起始提交。

- **Suspend VM** 停止计算、保留磁盘。**Resume VM** 恢复原磁盘，应用和后台任务要重启。**Destroy** 删除云机。删除前先保存重要改动，结束后到控制台核实。
- 默认申请 1 vCPU、2 GiB 内存、10 GiB 磁盘，使用 Node.js 22 镜像并开启 SSH 所需入站访问。默认空闲 60 分钟停机，停机后不自动删除。长任务可能在空闲判定时中断。参见[计费和生命周期](https://docs.boxlite.ai/cloud/box-lifecycle)。
- 在本机解压目录运行 `python3 -I boxlite_orca.py list` 查看本地记录和对应云机名。真实状态和费用以控制台为准。
- 如需公开预览，先在云机内启动监听 `0.0.0.0:3000` 的演示应用。把下面的 LOCAL_ID 替换为 list 第一列的值。在本机运行第一行获得公开链接，结束演示后运行第二行撤销。任何持有链接的人都可访问，切勿展示敏感信息。

   ```sh
   python3 -I boxlite_orca.py preview LOCAL_ID 3000 --public
   python3 -I boxlite_orca.py revoke LOCAL_ID 3000
   ```

## 私有项目与故障处理

默认只通过无凭据的 GitHub 地址获取公开提交。私有项目要先确认可以把代码传到云端。运行 `python3 -I boxlite_orca.py allow-snapshot /项目绝对路径` 后，该目录后续新建工作区会上传指定提交中的全部已跟踪文件和提交信息，包括误提交的密钥。不会传输前序历史、未提交文件或本机模型配置。仅支持 SHA-1 仓库，单次限制 80 MiB，不含子模块内容或 Git LFS 大文件。关闭授权用 `deny-snapshot`，已上传副本需单独删除。

创建中断或删除失败时，先用 list 和控制台核对具体的 orca- 开头云机名。先备份，再按[英文说明中的恢复步骤](README.md#defaults-and-recovery)处理。只删除插件或助手不会停掉云机。助手和密钥保存在本机 `~/.local/share/boxlite-orca`，不要把该目录发给别人。切换账号或卸载前先核对所有资源。

反馈问题时只发操作系统、Orca 和 BoxLite CLI 版本、卡在哪一步及脱敏报错。请勿提供 API Key、私钥或私有链接。此插件由社区独立发布，采用 [MIT 许可](LICENSE)。
