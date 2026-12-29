# HK1 Box 定时发刊

使用 Android 9、Termux 与 Termux:Boot。保持系统时区为上海，允许 Termux 后台运行，首次安装后打开一次 Termux:Boot。

1. 安装运行工具。使用新密钥文件名，保留设备已有的 SSH 配置。

   ```sh
   pkg install --no-install-recommends python git openssh cronie util-linux coreutils procps
   umask 077
   mkdir -p ~/.ssh ~/.config/edge-radar
   ssh-keygen -t ed25519 -N '' -f ~/.ssh/edge_radar
   cat ~/.ssh/edge_radar.pub
   ```

2. 仅将公钥添加到该仓库的 Deploy keys，勾选写权限。第一次 SSH 连接时对照 GitHub 公布的主机指纹核验。已有专用副本可跳过克隆。

   ```sh
   export GIT_SSH_COMMAND="ssh -i $HOME/.ssh/edge_radar -o IdentitiesOnly=yes"
   git clone git@github.com:h1vsyi/edge-radar.git ~/edge-radar
   cd ~/edge-radar
   git config core.sshCommand "$GIT_SSH_COMMAND -o BatchMode=yes"
   ```

3. 在盒子私有目录创建 `~/.config/edge-radar/env`，按需填入 `LLM_API_KEY='…'`、`LLM_BASE_URL='…'`、`LLM_MODEL='…'`。每行一个 shell 变量。用 `chmod 600 ~/.config/edge-radar/env` 限制访问。密钥不放进 Git、命令历史或 cron。缺少密钥时只使用储备稿。

4. 在仓库中运行以下命令。安装程序保留其他定时任务，单独创建 `~/.termux/boot/20-edge-radar` 启动 crond。重复执行不增加相同任务。

   ```sh
   bash scripts/install-cron.sh
   crontab -l
   pgrep -x crond
   bash scripts/hk1.sh
   ```

最后一条会实际检查及补发今天的日报。只检查数据可用 `python3 -m pipeline.daily verify`。每天 07:00 的日志在 `~/.cache/edge-radar/daily.log`。若需停用，在 `crontab -e` 里仅删除含 `edge-radar/scripts/hk1.sh` 的那一行，在仓库撤销专用部署密钥。
