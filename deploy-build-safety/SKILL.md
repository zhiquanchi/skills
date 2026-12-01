# Skill: deploy-build-safety

# 远程部署构建安全规范（先量机器，再动构建）

一切「部署应用到远程/生产服务器」类任务的前置检查规范。触发场景：部署、上线、发布、更新远程服务器上的应用；在远程机器上构建、编译、安装依赖；远程机器卡死/无响应的处置。

## 第一原则（先于一切）

1. **先判断机器性能，再决定在哪构建**。登录目标机器第一件事：
   ```bash
   nproc && free -m && df -h / && uptime
   ```
   阈值：**内存 < 4GB 或 可用内存 < 2GB 的机器，禁止在上面跑重型构建**——npm ci / vite build / webpack / cargo build / gradle / 大镜像 docker build 全部算重型构建。这类机器只做 `load + run` 或解包静态产物。
2. **构建绝不在生产机器上做**。在生产机器之外构建（本地开发机 / CI / 临时构建机），只把最终产物传上去：
   - Docker 应用：`docker buildx build --platform <目标架构> -t app:tag --load .` → `docker save | gzip`（通常几十 MB）→ scp → 服务器 `docker load` → `docker run`（挂卷、`--restart unless-stopped`）
   - 静态前端：本地 `build` 后 rsync 产物目录
   - 真没有本地构建条件时：按量付费云主机开一台大规格临时构建机，构建完传产物即释放，**不把生产机当构建机**
3. **生产机器上的更新只做**：`docker load` / 解包产物 / 重启容器/服务 / 增量替换文件。任何「在服务器上临时装依赖、跑一次构建试试」都是事故入口，先回第 1 条评估。

## 关键坑（每条都踩过的真实事故）

- **本地取消 ≠ 服务器端终止**：SSH 会话里发起的远程构建，本地 Ctrl+C / 命令取消后，服务器端的 buildkit/npm 仍会继续跑到耗尽资源。取消部署时必须显式登服务器清理（`pkill -9 -f "npm ci|vite|node"`、`systemctl restart docker` 断根 buildkit 任务、`docker builder prune -af` 清缓存）。
- **机器被压死的样子**：ping 通但 SSH 卡在 banner exchange 超时 → 资源耗尽（内存 thrash / CPU 打满）。此时 SSH 进不去，只能云控制台强制重启；重启本身就会杀掉构建任务。云 CLI 重启需要 RAM 子账号有对应产品权限，没有就直说让用户控制台操作，别空转。
- **远程命令的 shell 陷阱**：服务器默认 shell 可能是 fish/zsh，`$?`、`&&` 行为不同——远程命令一律 `bash -c "..."` 包裹。
- **常见端口先查占用**：绑 80/443/3000 前先 `ss -tlnp`；宿主机已有 nginx 等服务时改绑高位端口（如 3001），不动既有服务。
- **公网可达性**：云服务器端口通了 ≠ 公网能访问，安全组/防火墙要在清单里提醒用户检查。

## 事故档案

- 2026-09-30：1.7GB 内存阿里云 ECS（jszk-site 站点）上直接 `docker build`（npm ci + vite build），机器被压到 sshd 无响应，用户控制台强制重启恢复。既定流程改为：本地 OrbStack `buildx --platform linux/amd64` → save|gzip（131MB 镜像压到 38MB）→ scp → 服务器 load + run，绑 3001。
