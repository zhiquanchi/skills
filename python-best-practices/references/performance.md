# 性能、并发与生产运行

适用于：代码慢、内存持续上涨、要加并发、写 asyncio、设计超时与重试、准备上容器、review 资源与安全。

## 1. 并发模型选型

先问瓶颈在哪，再选模型。选错的代价通常是"加了并发反而更慢"。

```
瓶颈在哪？
├─ 等 I/O（HTTP / DB / 磁盘），连接数上百
│   └─ asyncio（高并发服务）；同步库用 asyncio.to_thread 包一层
├─ 等 I/O，但整条依赖链是同步栈（同步 ORM、boto3 同步客户端）
│   └─ ThreadPoolExecutor —— 不要为了"政治正确"硬改 async
├─ 纯 Python 计算，任务粒度 > 10ms，参数可 pickle
│   └─ ProcessPoolExecutor；3.14+ 可试 InterpreterPoolExecutor（省冷启动和内存，但仍要序列化）
├─ 计算发生在释放 GIL 的 C 扩展里（NumPy / Polars / lxml / zlib）
│   └─ 线程就够，上进程反而白付序列化成本
└─ free-threaded 构建（3.13 实验性，3.14 起受支持，3.15 官方 macOS 二进制默认带）
    └─ threading 可直接吃多核；先用 PYTHON_GIL=0 验证依赖兼容表，别假设
```

| 模型 | 适合 | 主要成本 | 典型坑 |
|---|---|---|---|
| `asyncio` | 高并发 I/O、长连接、流式 | 全链路必须 async，调试难 | 协程里调阻塞函数 = 整个循环卡住 |
| `threading` | 同步 I/O、阻塞库 | 共享状态要加锁 | 以为线程能加速纯 Python 计算（GIL 下不能） |
| `ProcessPool` | 纯 Python CPU、批处理 | 启动开销 + pickle + 内存翻倍 | 传大对象、不可 pickle；fork 后句柄失效 |
| `InterpreterPool`（3.14+） | 同进程多核，想避免进程开销 | 每解释器独立状态，需显式序列化 | 无法共享可变对象 |
| 多 worker 进程 | 服务层横向复制 | 每 worker 独立内存和连接池 | worker 数超过 CPU limit，调度抖动 |

## 2. 先测量，再优化

没有 profile 的"优化"基本是负收益。按这个顺序走：

| 目标 | 工具 |
|---|---|
| 函数级微基准 | `timeit -n 10000 -r 5`，看 **min** 而不是 mean（GC 默认被关闭） |
| 可回归的基准 | `pytest-benchmark` / `pytest-codspeed`，设相对阈值不进 CI 卡绝对值 |
| 命令行整体耗时 | `hyperfine --warmup 3 'python app.py'` |
| 函数调用热点 | `python -m cProfile -o out.prof -m myapp` → `snakeviz out.prof` |
| 生产低开销采样 | `py-spy top --pid PID` / `py-spy record -o cpu.svg --pid PID -d 30` |
| 3.15+ 内置采样 | `python -m profiling.sampling attach PID --flamegraph p.html` |
| 内存与泄漏 | `memray run -o out.bin -m myapp` → `memray flamegraph out.bin`（`--leaks` 查泄漏） |
| 协程阻塞 | `python -X dev`，异步调试模式会记录超过 `slow_callback_duration`（默认 100ms）的回调 |

cProfile 的读法：关注 **cumtime 高但 tottime 低** 的"转发型"函数，那是调用链入口；不要在叶子函数上瞎优化。

三个判断技巧：
- `py-spy dump` 连续三次指向同一个栈 → 卡在那个调用上
- RSS 单调上升且 GC 回收量不涨 → 泄漏，不是缓存
- p99 远高于 p95 → 有锁竞争、GC 停顿或连接池打满，不是平均开销问题

## 3. asyncio 正确用法

```python
# ❌ 阻塞事件循环
async def handler(url):
    return requests.get(url).json()

# ✅ 用异步客户端；只有同步库才 to_thread
async def handler(url):
    async with httpx.AsyncClient(timeout=5.0) as c:
        resp = await c.get(url)
    return resp.json()
    # 或者 data = await asyncio.to_thread(sync_lib.fetch, url)
```

```python
# ❌ 无强引用，异常静默丢失；gather 失败不取消兄弟任务
asyncio.create_task(send(x))
await asyncio.gather(*[send(x) for x in xs])

# ✅ 结构化并发：退出时 await、子任务失败自动取消兄弟
async with asyncio.TaskGroup() as tg:
    for x in xs:
        tg.create_task(send(x))
```

`gather` 仍有用武之地：需要"全部结果、失败也继续"时用 `gather(return_exceptions=True)`。`TaskGroup` 的代价是把失败包装成 `ExceptionGroup`，调用方要 `except*`。

超时用 `asyncio.timeout()`（3.11+），不要自己 `wait_for` 套娃；注意它会抛 `TimeoutError`，且在协程内部触发 `CancelledError`——**不要吞掉 `CancelledError`**，否则关机和超时都会失效。

**不要为了"用 async"而新增依赖。** 项目里已经在用 `requests`、`boto3`、同步 ORM 的，用 `asyncio.to_thread` 包一层就够了；为此引入 `httpx` 之类的异步客户端，要额外过依赖审计、镜像体积、安全扫描和团队认知成本，通常不划算。反过来，新项目从一开始就用异步客户端更干净。

## 4. 资源管理

```python
# ❌ 异常路径上必然泄漏
conn = pool.getconn()
...

# ✅ 显式生命周期；多层资源用 ExitStack
async with AsyncExitStack() as stack:
    http = await stack.enter_async_context(httpx.AsyncClient())
    db = await stack.enter_async_context(session_factory())
```

- 所有文件、连接、锁用 `with` / `async with`
- 应用级资源在 lifespan 启动时建池、关闭时 `await pool.close()`
- `atexit` 只做兜底，不要当主关闭路径
- 不要依赖 `__del__` 释放资源——它不保证被调用，也不保证顺序

大文件和大响应一律流式：

```python
with open(src, "rb") as f, open(dst, "wb") as out:
    shutil.copyfileobj(f, out, length=1 << 20)

async with client.stream("GET", url) as r:
    async for chunk in r.aiter_bytes(1 << 16):
        out.write(chunk)
```

## 5. 超时与重试

```python
# ❌ requests.get(url) 默认无超时，可能永久挂起
# ✅ 分项超时 + 有上限的退避 + jitter
for attempt in range(4):
    try:
        return await client.get(url, timeout=httpx.Timeout(5.0, connect=2.0))
    except (httpx.TimeoutException, httpx.TransportError):
        if attempt == 3:
            raise
        await asyncio.sleep(min(2 ** attempt, 8) * random.uniform(0.5, 1.5))
```

重试的四条纪律：
1. 只重试幂等操作，或带幂等键
2. 必须指数退避 **+ jitter**——固定间隔的重试会在故障时把下游打成同步雪崩
3. 必须有次数上限和总 deadline
4. 不要重试 4xx（除 429），那是调用方的问题

`httpx.Timeout` 要分开设 connect 和 read：连接超时短、读取超时长，否则慢接口会一直占着连接。

## 6. 常见加速手段

按投入产出排序：

1. **换实现，而不是加并发**：`collections.Counter` / `deque` / `bisect` 替手写循环；NumPy / Polars 替纯 Python 逐行计算。通常比并行的收益大一个量级。
2. **惰性求值**：生成器 + `itertools`，别把整个数据集变 list 再遍历。
3. **本地化查找**：热循环里 `append = out.append`、把模块级常量提到局部变量。
4. **字符串拼接用 `str.join`**，不要在循环里 `+=`。
5. **`dataclass(slots=True)` / `__slots__`**：省内存有效；3.11+ 之后提速已不明显，别当银弹。
6. **避免重复计算**：`functools.cache` / `lru_cache`，但注意缓存键必须可哈希且内存有界。

## 7. 安全红线

```python
# ❌ 命令注入 + 无超时
subprocess.run(f"convert {user_path} out.png", shell=True)

# ✅ 列表参数、超时、检查返回码
subprocess.run(["convert", "--", user_path, "out.png"],
               check=True, timeout=30, capture_output=True, text=True)

# ❌ 可远程执行代码
data = pickle.loads(payload)
cfg = yaml.load(text)

# ✅
data = json.loads(payload)
cfg = yaml.safe_load(text)
```

- `pickle` 只用于自己完全控制的内部数据；跨进程/跨网络一律 json 或 msgpack
- 依赖漏洞扫描进 CI：`uv audit`（2026 起，preview，走 lockfile）或 `pip-audit`
- 日志里不要落密码、token、完整身份证/卡号；结构化日志的 `extra` 同样会进采集管道

## 8. 部署

- **worker 数与 CPU limit 对齐，不是宿主机核数。** 容器 limit 1 核却开 9 个 worker，只会互相抢 CPU。常见起点是 4–12 个，最终以压测为准。
- K8s 上一容器一进程，横向复制交给编排器；多 worker 中每个 worker 再自建同规模进程池会让进程数平方膨胀。
- `uvicorn.workers` 已废弃，需要 gunicorn 集成用 `uvicorn-worker` 包；`uvicorn --workers` 用的是 spawn 而不是 pre-fork。
- 健康检查分 liveness（进程活着）和 readiness（能接流量）；readiness 要检查下游依赖。
- 结构化日志（JSON）+ trace_id 贯穿请求；日志走独立队列或线程，不要在事件循环里同步写网络。

## 9. 反模式

1. 没有 profile 就开始"优化"，或只测一次就下结论、进 CI 卡绝对耗时
2. async 路由里调同步 ORM、`requests`、`smtplib`、`.read()` 大文件
3. 把 CPU 密集计算塞进协程或 `gather`，然后怪 asyncio 慢
4. 任何"默认无超时"的客户端直接上线（requests / redis / 多数 DB 驱动）
5. 重试不带 jitter、不判幂等、上限过大
6. 每个请求新建 `httpx.Client` / 连接池 / 线程池；池容量与 worker 数不匹配
7. `except Exception: pass`；吞掉 `CancelledError`
8. 在事件循环里同步写日志或同步打点
9. 依赖 `__del__` 释放连接，`atexit` 当主关闭路径
10. `shell=True` 拼命令；`pickle` / `yaml.load` 处理外部数据
11. 容器里按宿主机核数设 worker
12. 在 3.11 项目里用 free-threading 或实验性 JIT 上生产

## 10. 版本注记

- **3.13**：free-threading（无 GIL）与 JIT 均为实验性
- **3.14**：PEP 779 起 free-threaded 构建不再标记实验性（但仍非默认）；新增 `InterpreterPoolExecutor`（PEP 734）
- **3.15**：官方 macOS 二进制默认安装 free-threading 支持；新增 `profiling` 包（PEP 799）与采样剖析器；JIT 仍实验性

free-threading 的单线程开销随负载和平台波动很大：官方 pyperformance 在 macOS aarch64 约 1%、x86-64 Linux 约 8%，社区实测常报 10–15%。不要互相套用结论，用 `PYTHON_GIL=0/1` 在**你的**负载上各测一遍。

JIT 收益同理：官方几何均值 7–12%，微基准能到 1.28x，但两者都不能外推到业务代码。