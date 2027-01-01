# 大豆包 · 飞牛离线版

本部署适用于 x86-64 飞牛 NAS。大豆包的源代码和本地试用站、飞牛离线部署站各自独立。线上没有导入 Mac 账号、会话、实例密钥和文件。

| 项目 | 配置 |
|---|---|
| 程序目录 | 存储空间 3 → 我的文件 → docker → dadoubao |
| 项目与服务 | dadoubao / archive |
| 数据 | Docker 命名卷 `dadoubao_records_v1`，在容器内挂载到 `/data` |
| 运行身份 | 容器内 UID、GID 均为 10001，根文件系统只读，未挂载 Docker 管理套接字或个人目录 |
| 私有源站 | 仅绑定 NAS 回环地址 `127.0.0.1:18780`，转发到容器 8000 |
| 公网入口 | `https://dadoubao.example.com/` |
| 管理员升级 | 同域名下的 `/maintenance/`，使用大豆包 0.5.0 系列的签名更新包 |

## 网关版本

当前源码包含 16 MiB 单片上传支持。已安装 0.5.0 的实例需要同时更新网关和网页应用才能使用单次 16 MiB 请求。更新网关后请从本地重新构建镜像，保留原有命名卷和应用版本记录。离线部署所需的镜像层、依赖和字体需另行准备。使用前将示例域名改为自己的域名。

## 首次启动

将 `dadoubao-fnos-0.5.0.zip` 解压到 docker 目录。确认 dadoubao 目录直接包含 docker-compose.yml 和 app 文件夹。Docker 中创建名为 dadoubao 的 Compose 项目，指定该目录和对应的配置文件并构建。离线包中含有官网 Python 镜像的 Linux/amd64 层、预构建网页、中文字体和依赖，无须在 NAS 上另装 Node 或 Python。

在飞牛 Docker 的 archive 容器中打开交互式终端，使用 /bin/sh，执行下方命令。每项输入完成后按回车，设置密码时不显示任何字符。无需初始化码。请勿把密码写进命令、配置文件或聊天记录。

```sh
python /app/manage.py register_admin
```

使用中文姓名、中文部门、账号、密码进行注册。看到「管理员注册成功」后才启用公网路由。空库的网页注册已锁定，已有账号后不能再次运行首位管理员注册命令。员工可在浏览器申请，管理员在「员工与部门」中审批。管理员登录后建议立即在「安全设置」开启双因素认证。

## 隧道

在 NAS 宿主机运行的 cloudflared 上只为大豆包新增 `dadoubao.example.com`，HTTP 源站使用 `127.0.0.1:18780`，保持原始 Host。避免在此子域名套用缓存一切、脚本重写等规则。应用会拒绝其他 Host，生产会话和 CSRF Cookie 仅通过 HTTPS 发送。原有其他域名的安全与本应用相互独立，需单独管理。建议后续使用 Cloudflare Access 或私网保护 NAS 管理入口。

## 数据和备份

**不要使用「删除数据卷」、`docker compose down -v` 或 Docker 卷清理工具。** 删除整个程序目录并不能备份数据。卷中包含 archive.sqlite3、secret、objects、updates 及可能的 SQLite 日志文件。网页回退保留当前数据。网页快照只包含数据库、实例密钥和版本清单。请另行做加密的异机全量备份。

下面是计划停机备份的示例，在 NAS 上的 Docker Compose 项目目录中运行。请先设置 `BACKUP_DIR` 为已授权的独立备份目录的绝对路径。操作前通知全员关闭编辑器，确认该目录可写、容量充足，备份文件按敏感数据妥善保管。命令无需将 Docker 管理套接字挂入应用。

```sh
(
  set -eu
  umask 077
  : "${BACKUP_DIR:?请先设置备份目录}"
  test -d "$BACKUP_DIR"
  d="$BACKUP_DIR/dadoubao-$(date +%Y%m%d-%H%M%S)"
  mkdir "$d"
  cp docker-compose.yml "$d/"
  id=$(docker compose ps -q archive)
  test -n "$id"
  docker compose stop archive
  trap 'docker compose start archive' EXIT
  docker cp "$id:/data/." - > "$d/data.tar.partial"
  tar -tf "$d/data.tar.partial" > "$d/index.txt"
  grep -q 'archive.sqlite3$' "$d/index.txt"
  grep -q '/\{0,1\}secret$' "$d/index.txt"
  mv "$d/data.tar.partial" "$d/data.tar"
)
```

同时保存对应的离线安装包和版本号。应在不连接公网的独立环境定期演练恢复。使用空的新卷，保持 UID 和 GID 10001，恢复文件后检查数据库完整性、登录、权限、原件、协作稿和升级历史。恢复旧数据可能恢复历史会话，重新开放访问前需核对账号和权限。

## 以后如何升级

应用修复使用管理员「系统升级」，选择签名 .zdup 文件，输入密码和启用后的动态验证码。升级前等待全部工作完成同步，升级后复核登录、原件、表格与权限。升级页的版本管理可以切换到同一基础版本内的旧程序。0.4.x 旧试用包不能用于本次新部署。

若数据库结构、基础镜像或内置维护程序变动，需要制作新的完整安装包，先停机并全量备份，保留原数据卷、域名与 Compose 项目名，使用新目录重建并验证。主 README 中依赖 .env 和 ZD_DATA 的脚本针对绑定目录版，不能直接用于这里的命名卷部署。
