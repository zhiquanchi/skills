# 聊天发送通道：Vue 1.0 内部方法调用（核心机密）

## 为什么点发送按钮无效

BOSS 聊天页（/web/geek/chat）的输入框是 **Vue 1.0 自定义富文本编辑器**（页面加载 `vue-core-v1.0.0.min.js`）。消息文本存在组件**内部 state**，contenteditable 的 DOM 内容只是渲染层。以下注入方式全部只写 DOM 不写 state，点发送=空发：

- `ele.input(text)`（DrissionPage 注入）
- CDP `Input.dispatchKeyEvent` / `Input.insertText`（isTrusted=true 也没用）
- CDP `Input.imeSetComposition`（中文输入法序列）
- 合成事件 `dispatchEvent(new InputEvent/InputEvent('paste'))`（bubbles=true 也无效）
- 对 `.btn-send` 坐标点击（还叠加上"下载App二维码浮层遮挡按钮"问题）

DOM 文字与 state 脱节的结果：文字躺在输入框里，切走即成**草稿**（会话列表显示红色`[草稿]`标记）。

## 唯一可靠通道：直接调组件方法

```javascript
// 输入框的父元素上挂着 Vue 实例（.chat-input 是 contenteditable div）
const vm = document.querySelector('.chat-input').parentElement.__vue__;

// 1) 伪 paste 事件写入内部 state（handlePaste 读 e.clipboardData.getData('text')）
const clip = {getData: t => msg, types: ['text/plain']};
vm.handlePaste({
  clipboardData: clip,
  originalEvent: {clipboardData: clip},   // 有的路径读 originalEvent，双保险
  preventDefault(){}, stopPropagation(){},
  target: document.querySelector('.chat-input')
});

// 2) 确认 state 已写入（必须！）
String(vm.getInputText());   // 应返回消息全文

// 3) 提交发送
vm.handleSubmit();            // 内部读 state，清空输入框，消息经 MQTT 发出
```

Python 侧：`tab.run_js(上述脚本, 招呼语字符串)`。

## ⚠️ 2026-10-08 修复：paste 与 submit 必须分开调用

当日实战发现：**`handlePaste` 与 `handleSubmit` 在同一个 `run_js` 调用里连着执行会随机静默失败**（返回 ok、state 已写入，但消息不发、输入框残留，实测 3/3 失败；而草稿已存在时单独调 `handleSubmit` 3/3 成功）。同期还发现 `handleSubmit` 前置依赖编辑器状态，**必须先 `input.focus()` 且显式 `vm.showEditor = true`**（旧版无此依赖）。

稳定发送流程（2026-10-08 实测 51/51 零失败）：

```javascript
// 第 1 次调用：focus + showEditor + handlePaste（只写 state）
const input = document.querySelector('.chat-input');
const vm = input.parentElement.__vue__;
input.focus();
try { vm.showEditor = true; } catch(e) {}
const msg = arguments[0];
const clip = {getData: t => msg, types: ['text/plain']};
const ev = {clipboardData: clip, originalEvent: {clipboardData: clip},
            preventDefault(){}, stopPropagation(){}, target: input};
vm.handlePaste(ev);
String(vm.getInputText()).length   // ≥5 才继续
```

```javascript
// 间隔 ~1.2s，第 2 次调用：focus + showEditor + handleSubmit
const input = document.querySelector('.chat-input');
const vm = input.parentElement.__vue__;
input.focus();
try { vm.showEditor = true; } catch(e) {}
vm.handleSubmit();
```

Python 侧：残留 ≥3 字时再补调一次 submit（不会重发——发送成功后 state 已清空，handleSubmit 空 state 时只清 DOM 不发）。

## 前置条件：会话窗口必须已激活

跳转到 `/web/geek/chat` 后，**只有正常"立即沟通/继续沟通"跳转过来的会话会自动激活**，此时发送才有效。人工从会话列表点击切换会话后立刻发送可能失效（激活时序未就绪）——需要等待 3-4s。已沟通过的会话重新进入方式：详情页点"继续沟通"按钮 → 直接跳转聊天页并激活该会话。

## 方法清单（vm 上可用，均为绑定代理，直接调用即可）

| 方法 | 作用 |
|---|---|
| `handlePaste(ev)` | 写入消息文本（伪事件需带 clipboardData.getData） |
| `getInputText()` | 读当前内部文本（state 同步判据） |
| `handleSubmit()` | 发送（内部校验 state 非空；空则清空 DOM 但不发） |
| `handleKeydown/Keyup(ev)` | 键盘事件处理（Enter 发送逻辑在此，但伪造事件触发不稳定，不推荐） |
| `setDraft(text)` | 设置草稿（**不可靠**：实测写入后 getInputText 读不到） |
| `enableSubmit` | 提交开关（true 时可发） |

组件实例用 Vue3 的 `__vueParentComponent` 找不到——必须用 Vue1 的 `__vue__`。若某天升级框架，重新用 `Object.keys(el)` 找实例挂载属性。

## 探错经验（为什么其他路都堵死）

- React 思路（找 `__reactProps`）：无此属性，页面无 React
- `getEventListeners` 探到的 click handler 为空对象（代理包装，toString 返回 native code）
- 主 bundle（app.*.js）里搜不到 setDraft/getInputText——编辑器组件在别的 chunk 或内联
- 真人能发是因为走 compositionend（中文输入法），CDP 无法伪造 composition 提交

## 验证纪律

发送成功的唯一标准：**发送后 `document.querySelector('.chat-input').textContent` 长度 < 3**，配合会话列表该条从 `[草稿]` 变为 `[送达]`。

禁止用 `tab.ele('text:消息片段')` 验证——输入框草稿文字就在页面 DOM 里，永远命中，这是 2026-10-01 造成 29 条假阳性"成功"的根因。
