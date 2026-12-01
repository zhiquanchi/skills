# 测试与质量保障

适用于：写测试、改测试、加覆盖率门槛、处理慢测试或 flaky、决定该 mock 什么。

## 1. 布局

`tests/` 与 `src/` 平级（不是放在包内部——否则会随 wheel 发布出去），并且**路径镜像被测模块**：

```
repo/
├── pyproject.toml
├── src/myapp/
│   ├── api/routes.py
│   ├── services/orders.py
│   └── adapters/stripe.py
└── tests/
    ├── conftest.py                      # 全局：settings、环境隔离
    ├── unit/
    │   ├── conftest.py                  # 纯内存 fake（Clock、Gateway）
    │   ├── services/test_orders.py      # 镜像 src/myapp/services/orders.py
    │   └── api/test_routes.py
    ├── integration/
    │   ├── conftest.py                  # session 级容器、事务回滚
    │   └── test_order_repository.py
    ├── e2e/test_checkout_flow.py        # 少量关键路径
    └── fixtures/                        # 只读样本数据，不放代码
```

镜像结构的意义是让人能一眼从 `test_orders.py` 找到 `orders.py`，也便于按目录分批跑。

各层职责：
- `unit/`：毫秒级，无 IO / 网络 / 真实时钟，覆盖分支和边界，占数量和数量的大头
- `integration/`：真实 DB / HTTP / 队列，验证 SQL、序列化、事务、重试、迁移
- `e2e/`：只覆盖 3–5 条营收或登录关键链路。失败时先怀疑环境，再怀疑代码

层级错配是最常见的浪费：单元测试连真实 DB（慢且脆），集成测试全 mock（等于没集成），两边都失去价值。

## 2. 配置

```toml
[tool.pytest.ini_options]
minversion = "8.0"
testpaths = ["tests"]
addopts = ["-ra", "--strict-markers", "--strict-config"]
filterwarnings = ["error"]
markers = ["slow: 慢测试，本地默认跳过", "integration: 需要外部服务"]
```

- `--strict-markers`：marker 拼错立即失败，而不是默默不生效
- `--strict-config`：配置项拼错立即失败
- `filterwarnings = ["error"]`：警告变错误。否则弃用警告会一直堆到某次升级集体爆掉

## 3. fixture

默认 `function` 作用域。持有资源时用 `yield` + `finally`：

```python
# tests/conftest.py —— 只放 fixture 和 hook，不放业务断言
import pytest
from myapp.config import Settings
from myapp.db import Database

@pytest.fixture(scope="session")
def settings():
    return Settings(env="test", db_url="sqlite://")

@pytest.fixture
def db(settings):
    database = Database(settings.db_url)
    database.migrate()
    try:
        yield database          # 交给测试用
    finally:
        database.rollback()     # 测试抛异常也一定会执行
        database.close()

@pytest.fixture(autouse=True)
def _isolate(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.chdir(tmp_path)  # 禁止测试写进仓库目录
```

分层原则：越靠近测试的 conftest 越具体。禁止"万能根 conftest"和满屏 autouse fixture——隐式依赖会让测试变得无法单独运行和定位。

xdist 注意：session 作用域 fixture 每个 worker 各执行一次。需要全局唯一资源（如端口、容器）时用文件锁或 `worker_id` 分支。

内置 fixture 优先：`tmp_path`、`monkeypatch`、`capsys`、`caplog`。行为可预期、自动清理，比自制工具函数稳。

## 4. 参数化

```python
@pytest.mark.parametrize(
    ("items", "expected"),
    [
        pytest.param([], 0, id="empty"),
        pytest.param([Item("book", 100)], 100, id="single-item"),
        pytest.param([Item("book", 100), Item("pen", 250)], 350, id="two-items"),
    ],
)
def test_total_sums_line_items(order, items, expected):
    order.add(*items)
    assert order.total == expected
```

给显式 `id`：失败输出可读，`-k single-item` 能精确跑单个场景。默认 id 是参数 repr，遇到对象或长字符串就变成噪音。

`pytest.raises` 的 `match` 走 `re.search`（不是全等），动态片段记得 `re.escape`：

```python
with pytest.raises(ValueError, match=r"quantity must be >= 0"):
    order.add(Item("book", 100), quantity=-1)
```

## 5. mock

**patch 打在"被使用的地方"，不是定义的地方。**

```python
# 被测模块写 from stripe import Charge 时，补丁要打在这个名字上
@patch("myapp.payments.stripe.Charge.create")
def test_pay(mock_create): ...
```

打在 `stripe.Charge.create` 会完全打空——模块已经持有了自己的引用。这是最常见的"测试假绿"来源。

**带 spec。** 裸 `MagicMock` 上拼错属性只会新建一个子 mock，断言照样通过：

```python
❌ client.charge_creat.assert_called_once()     # 拼错，永远通过

✅ create = mocker.patch(
       "myapp.payments.stripe.Charge.create",
       autospec=True,
       return_value={"id": "ch_1", "status": "succeeded"},
   )
   assert create.call_args.kwargs["idempotency_key"] == "k-1"
```

**优先对自有边界写 fake，而不是 mock 第三方。** 不要 mock 你不拥有的类型（Hynek 的经典论点）：断言"stripe 被调用了几次"会让测试和实现细节绑死，一重构就红。

```python
class FakeGateway:
    def __init__(self):
        self.charges = []

    def charge(self, amount: int, key: str) -> str:
        self.charges.append((amount, key))
        return "ch_1"

def test_pay_records_charge():
    gateway = FakeGateway()
    pay(Order(total=100), key="k-1", gateway=gateway)
    assert gateway.charges == [(100, "k-1")]
```

这就是依赖注入在测试上的回报：边界是自己的，就能用真对象替换。

## 6. 确定性

时间、随机数、UUID、网络、环境变量必须在测试内可控，否则 CI 会间歇性失败且不可复现。

```python
# 注入时钟，不要在业务代码里直接调 datetime.now()
class FakeClock:
    def __init__(self, now: datetime):
        self.now = now

    def __call__(self) -> datetime:
        return self.now
```

业务代码要为此留出接缝：把 `now()`、`uuid4()`、`random` 作为依赖传进来，或至少模块级可 patch 的薄包装函数。

## 7. 覆盖率

务实区间：

| 指标 | 建议 |
|---|---|
| 整体行 + 分支 | 78–85% 作为护栏 |
| 新代码 / patch 覆盖率 | ≥ 90% |
| 核心域（金额、权限、状态机） | ≥ 95%，或变异分数 ≥ 70% |

`fail_under` 从 75 起步、每季度 +2、只升不降。不要追 100%：覆盖率衡量"执行过"，不衡量"验证过"，追到 100% 只会奖励无断言测试和 `# pragma: no cover`。

配置：

```toml
[tool.coverage.run]
branch = true
parallel = true            # xdist 下必须开
source = ["src/myapp"]

[tool.coverage.report]
fail_under = 80
show_missing = true
exclude_also = [
    "if TYPE_CHECKING:",
    "raise NotImplementedError",
    "@overload",
    "class .*\\bProtocol\\):",
    "if __name__ == .__main__.:",
]
```

xdist 下要先 `coverage combine` 再 `report`，否则每个 worker 的计数互相覆盖。

`# pragma: no cover` 只用于平台分支、可选依赖 import、`__main__` 保护、`assert_never` 兜底、`Protocol`/`@overload`。优先写进 `exclude_also` 统一管理，而不是散落在代码里加 pragma。

`__main__.py` 这类薄壳（`from .cli import main; raise SystemExit(main())`）会长期显示 0% 覆盖。这是预期缺口，不要为它写测试——要么用 `omit` 排除，要么接受它（总量门槛足够高时无影响），但别用 `# pragma` 把它涂绿。

## 8. 属性测试（Hypothesis）

适合纯函数、round-trip（encode/decode、serialize/parse）、解析器、不变量。它是示例测试的**补充**，不是替代：

```python
from hypothesis import given, strategies as st

@given(st.lists(st.integers()))
def test_encode_decode_roundtrip(xs: list[int]) -> None:
    assert decode(encode(xs)) == xs
```

价值在于它会主动去找边界（空集、极值、重复元素、Unicode 怪字符），这些正是手写用例想不到的。不适合：涉及 IO、依赖精确错误消息、逻辑本身还没定型。

## 9. 其他工具

- **快照测试**（syrupy / inline-snapshot）：大块 JSON、生成的 schema、CLI help 文本。前提是快照 diff 必须人工 review——无脑 `--snapshot-update` 会让快照变橡皮图章。
- **pytest-benchmark / pytest-codspeed**：性能回归。只在固定 runner 上做，普通 CI 设阈值或跳过，否则噪声误报。
- **pytest-randomly**：打乱执行顺序，暴露测试间耦合。
- **变异测试**（mutmut / cosmic-ray）：抽查核心模块，验证断言是否真的有效。覆盖率骗得过，变异测试骗不过。
- **testcontainers / docker compose**：集成测试跑真实 Postgres / Redis，容器用 session 级，每个测试事务回滚。

## 10. 反模式

1. **巨型根 conftest 或满屏 autouse fixture** → 隐式依赖，测试无法单独运行，xdist 下行为诡异
2. **过度 mock**：mock 被测模块的内部函数、断言调用次数和顺序 → 重构即红，测试和实现强耦合
3. **patch 定义处、或用裸 `MagicMock`** → 补丁打空、拼错属性仍"通过"，制造假绿
4. **测试间共享可变状态**：模块级 list、DB 不清空、依赖执行顺序 → 并行或乱序即失败
5. **时间/随机/网络不受控** → 不可复现的 flaky，最消耗团队信任
6. **把 100% 覆盖率当 KPI 并批量加 pragma** → 指标好看，缺陷照旧
7. **快照当断言** → PR 里出现巨大不可读 diff，review 沦为盖章
8. **层级错配**：单元测试连真实 DB，集成测试全 mock → 两头不讨好
9. **测试命名描述实现而非行为**：`test_calls_repo_find_once` 而不是 `test_missing_user_raises_not_found`

## 11. 仍有争议的点

- **测试金字塔 vs Testing Trophy**：Kent C. Dodds 主张集成测试占比最大（前端语境），后端多数团队仍以单元测试为量的大头。共识是"少数关键路径必须有 e2e，纯逻辑必须有单元测试，中间怎么配取决于变更成本"。
- **一测试一断言**：多数团队认为是过度教条，一个测试验证一个行为、可以有多个相关断言更实用。
- **覆盖率门槛**：Scientific Python 建议"达到 100% 后再把 fail_under 设 100"；工程团队多用 80% 作护栏 + review + 变异测试补质量。