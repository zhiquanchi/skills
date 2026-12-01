# Chrome 调试端口环境准备

## 问题

Chrome 136+ 出于安全禁止**默认 user-data-dir** 使用 `--remote-debugging-port`：命令行带了参数但浏览器静默忽略，DrissionPage 连不上且无报错。日常 Chrome（154 实测）必中此坑。

## 解法：cookie 最小集拷贝

登录态在 cookie（macOS Chrome 的 cookie 用 Keychain "Chrome Safe Storage" 加密，key 按应用存不按 profile 路径存，拷贝后仍可解密）。

```bash
# 1. 优雅退出日常 Chrome（先确认无下载任务：lsof -p <pid> | grep crdownload）
kill -TERM $(pgrep -x "Google Chrome"); sleep 4

# 2. 拷贝最小集（Local State + Cookies 三件套）
P=~/Library/Application\ Support/Google/Chrome
T=~/Library/Application\ Support/ChromeZPAuto
mkdir -p "$T/Default/Network"
cp "$P/Local State" "$T/Local State"
cp "$P/Default/Cookies" "$T/Default/Cookies"
for ext in wal shm; do
  cp "$P/Default/Cookies-$ext" "$T/Default/Cookies-$ext" 2>/dev/null
  cp "$P/Default/Network/Cookies-$ext" "$T/Default/Network/Cookies-$ext" 2>/dev/null
done
cp "$P/Default/Network/Cookies" "$T/Default/Network/Cookies" 2>/dev/null

# 3. 独立 profile + 调试端口启动（⚠️ --remote-allow-origins 必须带：
#    2026-10-09 实测缺它时 DrissionPage 报 "Browser connect failed"，
#    实为 Chrome 拒绝 WebSocket 握手 403 Forbidden）
open -na "Google Chrome" --args \
  --user-data-dir="$HOME/Library/Application Support/ChromeZPAuto" \
  --remote-debugging-port=9222 --remote-allow-origins='*' \
  --no-first-run --no-default-browser-check

# 4. 验证
curl -s http://127.0.0.1:9222/json/version | head -3
# 若 Debug 连接问题，可用 python websocket 直连 webSocketDebuggerUrl 复现 403 验证
```

## 注意

- 日常 Chrome 重启后用户标签页丢失：启动参数加 `--restore-last-session=true` 可恢复（对默认 profile 有效）
- 日常 Chrome 与自动化实例可并存（不同 profile），用户随时可正常打开自己的 Chrome
- profile 副本只需建一次；cookie 过期（BOSS 网页登录约 1-2 周）后重跑拷贝步骤即可刷新登录态
- 若 cookie 拷贝后仍未登录（Keychain 权限弹窗被拒等），需要用户在自动化实例里手动登录一次，之后该 profile 独立保持登录态

## 登录态验证

```python
tab.get('https://www.zhipin.com/shanghai/')
nav = tab.ele('css:.nav-figure', timeout=3)   # 头像元素，title=用户名
print('登录为:', nav.attr('title') if nav else '未登录')
```

不要用 `text:登录` 判断——页面多处有"登录"字样（页脚/弹层），会误判。
