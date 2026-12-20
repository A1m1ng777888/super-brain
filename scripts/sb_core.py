#!/usr/bin/env python3
"""
SuperBrain Core - Infrastructure layer
Config management, workspace isolation, file I/O, ID generation.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""

import functools
import inspect
import json
import os
import sys
import time
import uuid
import copy
from pathlib import Path
from datetime import datetime, timezone

# Default data directory (can be overridden by SUPERBRAIN_DATA_DIR environment variable)
DEFAULT_DATA_DIR = os.path.expanduser(
    os.environ.get("SUPERBRAIN_DATA_DIR", "~/.workbuddy/super-brain")
)

# v3.9.4: 单一版本号来源（修复 DEFAULT_CONFIG/三处兜底四处漂移的审阅 P1-4）
# v3.13.0: 同步 bump（此前停留在 3.12.1，落后 SKILL.md 三个小版本）
# v3.15.0: 漂移四态 + 语义/治理分工 + 截断根因修复
# v3.16.1: 并发写丢失 / persona 锁错位 / 损坏静默清库 / 去重吞更正 / 时效未过滤
# v3.22.0: 记忆来源与有效期治理（sb_policy）+ 显式反馈 + 可选本地语义检索（v3.17–3.22 合并）
VERSION = "3.22.0"
# v3.13.1: 发布日期同样单点化（此前 `version` 子命令硬编码 2026-08-06，随版本一起漂移）
RELEASE_DATE = "2026-12-20"

# v3.9.5 P2-9: warmup 常量统一来源（消除 sb_reasoning/sb_entanglement 重复定义）
WARMUP_MEMORY_THRESHOLD = 15
WARMUP_SESSION_THRESHOLD = 3

# Default config
DEFAULT_CONFIG = {
    "version": VERSION,
    "data_dir": DEFAULT_DATA_DIR,
    "current_workspace": "default",
    "persona_workspace_path": None,  # v3.8.0: persona 层路径，None 时用默认 workspaces/persona/
    "simhash_bits": 64,
    "similarity_threshold": 0.65,
    "max_memories_per_load": 20,
    "self_check_interval_days": 7,
    "auto_extract": True,
    "token_optimization": {
        "context_compression": True,
        "max_context_memories": 10,
        "summary_mode": "structured"
    },
    "temporal": {
        "enabled": True,
        "conflict_detection": True,
        "conflict_overlap_warning": True
    },
    "search": {
        "dynamic_threshold": True,
        "base_quality_line": 0.1,
        "max_quality_line": 0.3,
        "score_ratio": 0.5,
        "coarse_filter_threshold": 0.05,
        "ternary_hash": True,
        "fuzzy_match": True,
        "word_network_expansion": True
    },
    "pipeline": {
        "definition_half_life_days": 365,
        "chitchat_half_life_days": 7,
        "hybrid_half_life_days": 90,
        "auto_archive_enabled": True
    },
    "perception": {
        "novelty_threshold": 0.55,
        "value_threshold": 0.2,
        "batch_mode": False
    },
    "entanglement": {
        "min_strength": 0.1,
        "max_expansions": 5,
        "cooccurrence_boost": 0.05
    },
    "skillopt": {
        "edit_budget": 4,
        "min_improvement": 0.01,
        "rejected_buffer_size": 20,
        "signal_weights": {
            "explicit": 1.0,
            "implicit": 0.3,
            "validation": 0.5
        }
    }
}


def get_timestamp():
    """Get current ISO 8601 timestamp."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def generate_id(prefix="mem"):
    """Generate a unique ID with prefix.

    R16 修复 (2026-07-10): 改用 UTC，与 get_timestamp() 时区一致，
    避免 ID 时间戳(本地)与 timestamp 字段(UTC)混淆。
    """
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    short_uuid = uuid.uuid4().hex[:8]
    return f"{prefix}_{ts}_{short_uuid}"


def ensure_dir(path):
    """Ensure directory exists, create if needed."""
    Path(path).mkdir(parents=True, exist_ok=True)
    return path


def load_config():
    """Load config from file, create default if not exists."""
    config_path = os.path.join(DEFAULT_DATA_DIR, "config.json")
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            # v3.9.1: 损坏时备份 + warning（与 read_memories/read_graph 一致）
            import shutil
            backup = f"config_corrupt_backup_{int(time.time())}.json"
            shutil.copy2(config_path, os.path.join(DEFAULT_DATA_DIR, backup))
            print(f"  ⚠ load_config: corrupt — backed up to {backup}: {e}", file=sys.stderr)
    return copy.deepcopy(DEFAULT_CONFIG)  # v3.9.1: deepcopy 防嵌套字典污染


def save_config(config):
    """Save config to file (atomic via write_json)."""
    ensure_dir(DEFAULT_DATA_DIR)
    config_path = os.path.join(DEFAULT_DATA_DIR, "config.json")
    write_json(config_path, config)  # B6: 统一走原子写


def resolve_workspace(*, initialize=True):
    """v3.8.0: 从 cwd 向上找 .workbuddy 标记，解析项目 workspace 名。

    解析链：
    1. os.getcwd() → 向上爬找 .workbuddy/ 目录
    2. 找到 → 取父目录名当 workspace 名（如 "my-project"）
       - 排除用户主目录（~/.workbuddy 是平台全局配置，不是项目标记）
    3. workspace 不存在 → ensure_workspace() 自动建（initialize=False 只解析名称）
    4. 找不到 .workbuddy（或只有主目录的）→ fallback config.current_workspace → "default"

    Returns:
        str: 解析出的 workspace 名
    """
    home = Path.home()
    cwd = Path(os.getcwd())
    current = cwd
    # 向上爬，最多 10 层
    for _ in range(10):
        if (current / ".workbuddy").is_dir():
            # 排除用户主目录——~/.workbuddy 是平台全局配置，不是项目标记
            if current == home:
                break
            # 找到项目级 .workbuddy 标记，取父目录名当 workspace 名
            ws_name = current.name
            if initialize:
                ensure_workspace(ws_name)
            return ws_name
        if current.parent == current:
            break  # 到根目录了
        current = current.parent
    # 没找到项目级 .workbuddy，fallback
    config = load_config()
    return config.get("current_workspace", "default")


def _resolve_persona_dir():
    """纯路径解析 persona 目录——不建目录、不建文件。

    锁获取前必须无副作用（与 workspace_lock 同一约束）：多进程首写同一新
    persona 库时，若在持锁前就 os.replace 初始化文件，会撞 WinError 5。
    """
    config = load_config()
    persona_path = config.get("persona_workspace_path")
    if persona_path:
        return persona_path
    data_dir = config.get("data_dir", DEFAULT_DATA_DIR)
    return os.path.join(data_dir, "workspaces", "persona")


def get_persona_workspace_dir():
    """v3.8.0: 获取 persona workspace 目录（常驻身份记忆层）。

    路径来源（优先级）：
    1. config.persona_workspace_path（用户显式配置，绝对路径）
    2. ~/.workbuddy/super-brain/workspaces/persona/（默认 fallback）

    persona workspace 是跨项目常驻的——砚的身份记忆（60/40、分歧账本、
    对外展示立场、阅读偏好等）存在这里，不随 cwd 切换而变。
    对应 Freehold L1（始终自有的数据主权层）。

    Returns:
        str: persona workspace 的绝对路径
    """
    persona_path = _resolve_persona_dir()
    if load_config().get("persona_workspace_path"):
        _initialize_workspace(persona_path, "persona")
    return persona_path


def read_persona_memories(strict=False):
    """v3.8.0: 读取 persona workspace 的全部记忆。

    用于双层召回——search()/get_context() 在搜 project workspace 后，
    再搜 persona workspace，合并去重。

    v3.16.1 (SB-03)：与 read_memories 对齐——文件存在但解析失败时
    **必须生成损坏副本**（原版 persona 层静默返回 []，且不留副本，
    损坏后追加会静默清库）。读路径不再创建目录与文件（SB-04）。
    strict=True 时损坏直接抛 CorruptStoreError（写事务用）。

    Returns:
        list: persona 记忆列表，若 persona workspace 不存在或空则返回 []
    """
    persona_dir = _resolve_persona_dir()
    memories_path = os.path.join(persona_dir, "memories.json")
    if strict:
        return _read_memory_list(memories_path)
    data = read_json(memories_path)
    if data is None:
        if os.path.exists(memories_path):
            _backup_corrupt(memories_path, "memories_corrupt_backup")
        return []
    return data


def write_persona_memories(memories):
    """v3.8.0: 写入 persona workspace 的记忆。

    用于 --persona flag 的 memory add / longterm ingest。
    """
    persona_dir = get_persona_workspace_dir()
    ensure_dir(persona_dir)
    memories_path = os.path.join(persona_dir, "memories.json")
    write_json(memories_path, memories)
    # 更新 meta
    meta_path = os.path.join(persona_dir, "meta.json")
    meta = read_json(meta_path) or {}
    meta["memory_count"] = len(memories)
    write_json(meta_path, meta)


def get_workspace_dir(workspace_name=None):
    """Get workspace directory path.

    v3.8.0 变更：workspace_name=None 时，从直接回退 config.current_workspace
    改为先试 resolve_workspace()（cwd→.workbuddy 自动绑定），找不到再 fallback。
    显式传入 workspace_name 时行为不变（向后兼容）。
    """
    config = load_config()
    if workspace_name is None:
        workspace_name = resolve_workspace()
    data_dir = config.get("data_dir", DEFAULT_DATA_DIR)
    return os.path.join(data_dir, "workspaces", workspace_name)


def ensure_workspace(workspace_name=None):
    """Ensure workspace directory and files exist."""
    if workspace_name is None:  # v3.9.1: 提前解析，避免 meta name 字段写"default"
        workspace_name = resolve_workspace()
    ws_dir = get_workspace_dir(workspace_name)
    _initialize_workspace(ws_dir, workspace_name)
    return ws_dir


def _initialize_workspace(ws_dir, workspace_name):
    # Recheck under lock so a concurrent first read cannot erase the first write.
    memories_path = os.path.join(ws_dir, "memories.json")
    graph_path = os.path.join(ws_dir, "graph.json")
    meta_path = os.path.join(ws_dir, "meta.json")
    if all(os.path.exists(p) for p in (memories_path, graph_path, meta_path)):
        return
    with _dir_lock(ws_dir):
        if not os.path.exists(memories_path):
            write_json(memories_path, [])
        if not os.path.exists(graph_path):
            write_json(graph_path, {"nodes": {}, "edges": {}})
        if not os.path.exists(meta_path):
            write_json(meta_path, {
                "name": workspace_name or "default",
                "created_at": get_timestamp(),
                "memory_count": 0,
                "node_count": 0,
                "edge_count": 0,
                "last_self_check": None
            })


def list_workspaces():
    """List all workspace names."""
    config = load_config()
    data_dir = config.get("data_dir", DEFAULT_DATA_DIR)
    ws_root = os.path.join(data_dir, "workspaces")
    if not os.path.exists(ws_root):
        return []
    return [d for d in os.listdir(ws_root)
            if os.path.isdir(os.path.join(ws_root, d))]


def switch_workspace(name):
    """Switch current workspace."""
    # v3.9.1: 校验名称不含路径分隔符，防止目录穿越
    if not name or "/" in name or "\\" in name or ".." in name:
        raise ValueError(f"Invalid workspace name: {name!r}")
    config = load_config()
    config["current_workspace"] = name
    save_config(config)
    ensure_workspace(name)
    return name


class CorruptStoreError(RuntimeError):
    """存储文件存在但不可解析（截断 / 非法编码 / 权限错误）。

    v3.16.1 (SB-03)：原版 read_json 用同一个 None 表示「文件不存在」和
    「解析失败」，上层拿到 None 当空列表继续写，直接把损坏文件覆盖成
    只剩新记录——静默清库。写事务必须拒绝继续，由 CLI 返回非零退出码。
    """

    def __init__(self, path, reason):
        super().__init__(f"corrupt store: {path} ({reason})")
        self.path = path
        self.reason = reason


def _backup_corrupt(path, prefix):
    """把损坏文件复制一份留证，返回备份路径（失败返回 None）。"""
    import shutil
    backup_name = f"{prefix}_{int(time.time())}.json"
    backup_path = os.path.join(os.path.dirname(path), backup_name)
    try:
        shutil.copy2(path, backup_path)
    except (IOError, OSError) as e:
        print(f"  ⚠ 损坏副本生成失败 {path}: {e}", file=sys.stderr)
        return None
    print(f"  ⚠ 检测到损坏文件，已备份为 {backup_name}（原文件未改动）",
          file=sys.stderr)
    return backup_path


def read_json(path):
    """Read JSON file safely.（宽松版：缺失与损坏都返回 None）

    保留原语义供只读路径使用（search / list / stats / selfcheck / dashboard）。
    **写事务不要用它**——必须用 read_json_strict 区分缺失与损坏。
    """
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError, UnicodeDecodeError) as e:
        # v3.4.3 fix: warn instead of silent None — prevents read_memories
        # from returning [] and causing write_memories to overwrite with loss
        # v3.9.5 P1-8: 增捕 UnicodeDecodeError — 二进制/非 UTF-8 文件先前直接崩溃
        print(f"  ⚠ read_json: failed to parse {path}: {e}", file=sys.stderr)
        return None


def read_json_strict(path, retries=3, retry_delay=0.05, *, missing=None):
    """严格读：文件不存在返回 missing，其他读取错误抛 CorruptStoreError。

    v3.16.1 (SB-03)。OSError 走有限重试——Windows 上并发读者持句柄会让读
    短暂失败，重试后仍失败才判定为不可用，避免把瞬时争用误判成损坏。
    """
    last_err = None
    for attempt in range(retries):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return missing
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            # 内容本身坏了，重试无意义
            raise CorruptStoreError(path, f"parse failed: {e}") from e
        except (IOError, OSError) as e:
            last_err = e
            if attempt < retries - 1:
                time.sleep(retry_delay)
    raise CorruptStoreError(path, f"io error after {retries} attempts: {last_err}")


def _read_memory_list(path):
    """A missing store can be initialized. JSON null or malformed records cannot."""
    records = read_json_strict(path, missing=[])
    if not isinstance(records, list):
        raise CorruptStoreError(path, "expected a JSON array of memories")
    for i, record in enumerate(records):
        if not isinstance(record, dict) or not record.get("id"):
            raise CorruptStoreError(path, f"invalid memory at index {i}: expected an object with an id")
    return records


def write_json(path, data):
    """Write JSON file safely.

    B6 修复 (2026-07-10): 原子写——先写 .tmp 再 os.replace，避免写入过程崩溃导致文件损坏。
    os.replace 是跨平台原子操作 (Windows/Linux/macOS 均支持)，崩溃时 .tmp 残留但不污染原文件。
    v3.9.5 P1-6: tmp 名加 PID——双进程同 workspace 并发写时避免共用 .tmp 互踩。

    v3.13.1 (2026-09-11) Windows 降级路径：
      os.replace 在目标文件被并发读者持有句柄时**必然**抛 PermissionError(WinError 5)
      ——实测 100/100。且三条替代路均被实测否决：
        ① 读者改用 FILE_SHARE_DELETE 打开：仍 100/100 失败（CreateFileW err=0，模式生效但无帮助）；
        ② 写入端重试：读者持续持有时 100/100 失败，且耗时从 0.38s 膨胀到 50s；
        ③ 消除读路径：读操作本就不该加锁（search/list/外部客户端并发读），不可行。
      故保留原子写为快路径，冲突时降级为「备份 → 原地覆盖 → 写后校验」，校验失败则回滚。
      降级写丢失原子性，但所有写事务都在 workspace_lock 内串行执行，不存在并发写者；
      无锁读者有极小概率读到半截，read_json 会告警并返回 None（不写回，无清库风险）。
    """
    ensure_dir(os.path.dirname(path))
    tmp_path = f"{path}.tmp.{os.getpid()}"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    try:
        os.replace(tmp_path, path)  # 原子重命名（快路径）
        return True
    except PermissionError:
        return _write_json_degraded(path, data, tmp_path)


def _write_json_degraded(path, data, tmp_path):
    """os.replace 被读句柄阻塞时的降级写：备份 → 覆盖 → 校验 → 失败回滚。

    直接 open(path, "w") 能够穿过读句柄（实测 0/100 失败）——因为内置 open 的
    共享模式是 FILE_SHARE_READ|FILE_SHARE_WRITE，不禁止他人以 GENERIC_WRITE 打开；
    被禁止的只有需要重命名/DELETE 语义的 os.replace。
    """
    backup = None
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                backup = f.read()
        except (IOError, OSError, UnicodeDecodeError):
            backup = None

    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        with open(path, "r", encoding="utf-8") as f:
            json.load(f)  # 写后校验：确认落盘内容可解析
    except Exception:
        if backup is not None:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(backup)
            except Exception:
                pass
        raise
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
    return True


# ─── 跨进程写锁（2026-08-30 并发安全修复）──────────────────────────────
# 背景：DSH（鲸砚）/ WorkBuddy（砚）/ tdai-memory 三个客户端会同时写同一份
# 超脑库。write_json 的原子写只保证文件不损坏，挡不住 read→modify→write
# 序列的 lost update（后写者覆盖先写者的新增）。此锁提供 workspace 级互斥：
#   - 跨进程：阻塞式文件锁（Windows msvcrt / POSIX fcntl）
#   - 进程内：可重入（auto_store → add_memory 嵌套不死锁）
# 锁的正确位置是「写事务函数」层（sb_memory.add_memory 等），不是 write_json 层
# ——锁住写不锁读，防不了基于旧数据构造完整列表的竞态。

import threading  # noqa: E402
from contextlib import contextmanager  # noqa: E402

try:
    import msvcrt  # Windows
    _HAS_MSVCRT = True
except ImportError:  # POSIX
    import fcntl
    _HAS_MSVCRT = False

# Re-entry belongs to one thread, never to all threads in the process.
_local_locks = {}
_lock_registry_guard = threading.Lock()
_held_dirs = threading.local()


def _acquire_os_lock(f):
    """阻塞式锁定已打开的文件对象（自旋重试，兼容 msvcrt 无限阻塞语义）。"""
    if _HAS_MSVCRT:
        while True:
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                return
            except OSError:
                time.sleep(0.05)
    else:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)


def _release_os_lock(f):
    if _HAS_MSVCRT:
        try:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass  # 进程退出时 OS 自动释放；此处失败仅影响锁文件复用
    else:
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)


@contextmanager
def _dir_lock(target_dir):
    """按**实际目标目录**加跨进程写锁（可重入）——锁与写入目标必须一致。

    v3.16.1 (SB-02)：原版只有 workspace_lock(workspace)，锁目录由调用方传入的
    workspace 名推导；而 persona 分支写的是 get_persona_workspace_dir() 指向的
    另一个目录。两个调用方（CLI 传 persona=True / 适配器传 workspace="persona"）
    最终写同一份文件却锁不同目录 → 并发写丢失。修法：锁按规范化后的实际目标
    目录选取，与调用方怎么传参无关。

    锁文件：<target_dir>/.write.lock（空文件，仅承载锁语义，不入备份）。
    阻塞等待其他进程释放——写入都是重要语义，不设超时放弃。
    """
    # 注意：这里只用 ensure_dir 建目录，不能在此初始化 meta/memories——
    # 此刻锁尚未持有，多进程首写同一新库时 os.replace 会撞 WinError 5。
    # 初始化留给事务函数内部的 read_memories（那时已持锁）。
    ensure_dir(target_dir)
    key = os.path.normcase(os.path.realpath(target_dir))
    with _lock_registry_guard:
        if key not in _local_locks:
            _local_locks[key] = threading.RLock()
        lock = _local_locks[key]
    with lock:
        if not hasattr(_held_dirs, "paths"):
            _held_dirs.paths = set()
        if key in _held_dirs.paths:
            yield
            return
        with open(os.path.join(target_dir, ".write.lock"), "a+") as handle:
            _acquire_os_lock(handle)
            _held_dirs.paths.add(key)
            try:
                yield
            finally:
                _held_dirs.paths.remove(key)
                _release_os_lock(handle)


@contextmanager
def workspace_lock(workspace=None):
    """project workspace 级跨进程写锁（可重入）。

    用法：在「读→改→写」完整事务的写函数外层包 with workspace_lock(ws): ...
    注意：persona 层请用 persona_lock()——两者锁的是不同目录，
    单一命令内按固定顺序获取（project → persona）即无死锁风险。
    """
    with _dir_lock(get_workspace_dir(workspace)):
        yield


@contextmanager
def persona_lock():
    """persona 层跨进程写锁（可重入）。

    v3.16.1 (SB-02)：锁目录取 _resolve_persona_dir()——即 config 里
    persona_workspace_path 指向的真实目录，与 project workspace 无关。
    纯路径解析、无副作用，持锁前不创建任何数据文件。
    """
    with _dir_lock(_resolve_persona_dir()):
        yield


def write_locked(func):
    """Lock the actual store throughout a read-modify-write, including positional calls."""
    signature = inspect.signature(func)

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        bound = signature.bind(*args, **kwargs)
        if bound.arguments.get("persona"):
            lock = persona_lock()
        else:
            if bound.arguments.get("workspace") is None:
                bound.arguments["workspace"] = resolve_workspace()
            lock = workspace_lock(bound.arguments["workspace"])
        with lock:
            return func(*bound.args, **bound.kwargs)

    return wrapper


def read_memories(workspace=None, strict=False):
    """Read all memories from workspace.

    strict=False（默认，只读路径）：损坏时备份 + 返回 []，行为与 v3.16.0 一致。
    strict=True（写事务必须用）：损坏时抛 CorruptStoreError，**拒绝继续**。
    v3.16.1 (SB-03)：写路径拿 [] 继续写 = 静默清库，必须由调用方显式失败。
    """
    ws_dir = ensure_workspace(workspace)
    path = os.path.join(ws_dir, "memories.json")
    if strict:
        return _read_memory_list(path)
    data = read_json(path)
    if data is None:
        if os.path.exists(path):
            # v3.4.3 fix: file exists but JSON is corrupt — do NOT return []
            # Returning [] would cause write_memories to overwrite and lose data.
            # Instead, back up the corrupt file and return [] only after backup.
            _backup_corrupt(path, "memories_corrupt_backup")
            print("  ⚠ read_memories: 返回空列表（损坏文件已备份，未删除）",
                  file=sys.stderr)
        return []
    return data


def write_memories(memories, workspace=None):
    """Write memories to workspace."""
    ws_dir = ensure_workspace(workspace)
    path = os.path.join(ws_dir, "memories.json")
    write_json(path, memories)
    # v3.9.1: meta 更新失败不应阻断主写入
    try:
        meta_path = os.path.join(ws_dir, "meta.json")
        meta = read_json(meta_path) or {}
        meta["memory_count"] = len(memories)
        write_json(meta_path, meta)
    except Exception as e:
        print(f"  ⚠ write_memories: meta update failed: {e}", file=sys.stderr)


def bump_access_stats(mem_ids, workspace=None):
    """在锁内重读最新数组，只合并命中 ID 的访问计数（SB-01 修复）。

    v3.16.1：原版 search() 在**检索开始时**读到的旧数组上改 access_count，
    结束时整数组写回。检索期间其他进程新增的记忆会被这次写回抹掉
    （实测复现：seed 保留、并发新增丢失）。修法：
      1. 持锁后**重新读盘**，拿到包含并发新增的最新数组；
      2. 只按 ID 改 access_count / last_accessed，不碰其他字段；
      3. 命中 ID 已不存在（并发删除/归档）则跳过，绝不复活旧内容。
    读路径本身仍无锁——检索不加排他锁，只把「回写」这一个小事务锁住。

    Returns:
        int: 实际更新的条数
    """
    if not mem_ids:
        return 0
    ids = set(mem_ids)
    with _dir_lock(get_workspace_dir(workspace)):
        memories = read_memories(workspace, strict=True)
        now_ts = get_timestamp()
        updated = 0
        for m in memories:
            if m.get("id") in ids:
                m["access_count"] = m.get("access_count", 0) + 1
                m["last_accessed"] = now_ts
                updated += 1
        if updated:
            write_memories(memories, workspace)
        return updated


def read_graph(workspace=None, strict=False):
    """Read knowledge graph from workspace."""
    ws_dir = ensure_workspace(workspace)
    path = os.path.join(ws_dir, "graph.json")
    if strict:
        graph = read_json_strict(path)
        if not isinstance(graph, dict) or not all(
            isinstance(graph.get(key), dict) and
            all(isinstance(entry, dict) for entry in graph[key].values())
            for key in ("nodes", "edges")
        ):
            raise CorruptStoreError(path, "expected graph with nodes and edges maps")
        return graph
    data = read_json(path)
    # v3.9.1: 与 read_memories 一致——损坏时备份 + warning
    if data is None and os.path.exists(path):
        import shutil
        backup_name = f"graph_corrupt_backup_{int(time.time())}.json"
        shutil.copy2(path, os.path.join(ws_dir, backup_name))
        print(f"  ⚠ read_graph: JSON corrupt — backed up to {backup_name}", file=sys.stderr)
        return {"nodes": {}, "edges": {}}
    return data if data else {"nodes": {}, "edges": {}}


def write_graph(graph, workspace=None):
    """Write knowledge graph to workspace."""
    ws_dir = ensure_workspace(workspace)
    path = os.path.join(ws_dir, "graph.json")
    write_json(path, graph)
    # v3.9.1: meta 更新失败不应阻断主写入
    try:
        meta_path = os.path.join(ws_dir, "meta.json")
        meta = read_json(meta_path) or {}
        meta["node_count"] = len(graph.get("nodes", {}))
        meta["edge_count"] = len(graph.get("edges", {}))
        write_json(meta_path, meta)
    except Exception as e:
        print(f"  ⚠ write_graph: meta update failed: {e}", file=sys.stderr)


def read_meta(workspace=None):
    """Read workspace metadata."""
    ws_dir = ensure_workspace(workspace)
    path = os.path.join(ws_dir, "meta.json")
    return read_json(path) or {}


def write_meta(meta, workspace=None):
    """Write workspace metadata."""
    ws_dir = ensure_workspace(workspace)
    path = os.path.join(ws_dir, "meta.json")
    write_json(path, meta)


def update_meta(key, value, workspace=None):
    """Update a single meta field."""
    meta = read_meta(workspace)
    meta[key] = value
    write_meta(meta, workspace)


# ===================================================================
# v3.1.0: Session Lifecycle Protocols (会话生命周期协议)
# ===================================================================

def session_start(workspace=None):
    """
    T1 — Session start protocol.
    
    1. Increment session counter
    2. Check for crashed previous session
    3. Retrieve relevant memories and project context
    4. Output a session briefing
    
    Returns: dict with session briefing
    """
    meta = read_meta(workspace)  # v3.9.1: 移除 "or default"，与 write_meta 一致避免跨空间污染
    previous_count = meta.get("session_count", 0)
    meta["session_count"] = previous_count + 1
    meta["last_session_start"] = get_timestamp()
    write_meta(meta, workspace)
    
    # Check warmup status
    # v3.9.5 P2-12 说明: 以下延迟 import 是避免循环依赖的刻意设计
    # (sb_core 作为基础设施层, 但 session_briefing/health_check 等诊断函数
    #  需要调用领域层如 sb_memory/sb_pipeline/sb_graph — 属于分层诊断职责而非核心 IO。
    #  延迟 import 在函数体内做, 其余模块不因 sb_core 加载触发领域层初始化链。)
    from sb_memory import read_memories as _rmem
    memories = _rmem(workspace)
    active = [m for m in memories if m.get("status") == "active"]
    active_count = len(active)
    
    # Detect depressed memories (about to expire)
    from sb_pipeline import compute_decay_factor
    from datetime import datetime as _dt, timezone as _tz
    now = _dt.now(_tz.utc)
    low_retention = []
    for m in active:
        cat = m.get("attributes", {}).get("content_category", "hybrid")
        decay = compute_decay_factor(m, cat, now)
        if decay < 0.15:
            low_retention.append({
                "id": m["id"],
                "content": m.get("content", "")[:60],
                "retention": round(decay, 4)
            })
    
    # Check for unresolved items
    unresolved = [m for m in active if m.get("attributes", {}).get("status") == "unresolved"]
    
    briefing = {
        "protocol": "T1_session_start",
        "session_number": meta["session_count"],
        "warmup": active_count < WARMUP_MEMORY_THRESHOLD or meta["session_count"] < WARMUP_SESSION_THRESHOLD,
        "active_memories": active_count,
        "total_memories": len(memories),
        "unresolved_items": len(unresolved),
        "low_retention_items": len(low_retention),
        "low_retention_detail": low_retention[:5],
        "tip": _session_tip(meta["session_count"], active_count)
    }
    
    return briefing


def session_end(workspace=None):
    """
    T2 — Session end protocol (收尾安全网).
    
    1. Anti-pollution check on recent additions
    2. Mark session as completed in meta
    3. Generate session summary
    
    Returns: dict with session summary
    """
    meta = read_meta(workspace)
    meta["last_session_end"] = get_timestamp()
    meta["session_complete"] = True
    
    # Increment completed session count
    completed = meta.get("completed_sessions", 0)
    meta["completed_sessions"] = completed + 1
    write_meta(meta, workspace)
    
    from sb_memory import read_memories as _rmem
    memories = _rmem(workspace)
    active = [m for m in memories if m.get("status") == "active"]
    
    # Count recent additions (last session)
    auto_ingested = sum(1 for m in active if m.get("attributes", {}).get("auto_ingested"))
    
    return {
        "protocol": "T2_session_end",
        "session_number": meta["session_count"],
        "completed_sessions": meta["completed_sessions"],
        "active_memories": len(active),
        "auto_ingested_ratio": f"{auto_ingested}/{len(active)}",
        "tip": "Run 'SB pipeline cleanup' periodically to remove decayed memories."
    }


def periodic_health_check(workspace=None):
    """
    T3 — Periodic health check (7-dimensional scan).
    
    1. Total count check
    2. Conflict detection
    3. Orphan detection
    4. Garbage collection (decayed items)
    5. Pattern extraction quality
    6. Index integrity
    7. Backpressure from legacy items
    
    Returns: dict with health report
    """
    from sb_memory import read_memories as _rmem
    from sb_pipeline import compute_decay_factor, cleanup_memories
    from datetime import datetime as _dt, timezone as _tz
    
    memories = _rmem(workspace)
    active = [m for m in memories if m.get("status") == "active"]
    now = _dt.now(_tz.utc)
    
    # 1. Total count
    total = len(memories)
    active_count = len(active)
    deprecated_count = sum(1 for m in memories if m.get("status") == "deprecated")
    superseded_count = sum(1 for m in memories if m.get("status") == "superseded")
    
    # 2. Conflict detection - check for temporal overlaps
    conflicts = 0
    from collections import defaultdict
    by_entity = defaultdict(list)
    for m in active:
        entity = (m.get("entity", "general").lower(), m.get("type", "fact"))
        by_entity[entity].append(m)
    for entity_group in by_entity.values():
        if len(entity_group) > 1:
            for i in range(len(entity_group)):
                for j in range(i + 1, len(entity_group)):
                    vf1 = entity_group[i].get("valid_from")
                    vf2 = entity_group[j].get("valid_from")
                    vu1 = entity_group[i].get("valid_until")
                    vu2 = entity_group[j].get("valid_until")
                    if vf1 and vf2 and vu1 and vu2:
                        if vf1 <= vu2 and vu1 >= vf2:
                            conflicts += 1
    
    # 3. Orphan detection - memories with no graph edges
    from sb_graph import read_graph as _rg
    graph = _rg(workspace)
    all_graph_ids = set()
    nodes = graph.get("nodes", {})
    if isinstance(nodes, dict):
        for n in nodes.values():
            if isinstance(n, dict):
                all_graph_ids.add(n.get("id", ""))
    elif isinstance(nodes, list):
        for n in nodes:
            if isinstance(n, dict):
                all_graph_ids.add(n.get("id", ""))
    orphan_count = sum(1 for m in active if m["id"] not in all_graph_ids)
    
    # 4. GC status
    gc_candidates = 0
    for m in active:
        cat = m.get("attributes", {}).get("content_category", "hybrid")
        decay = compute_decay_factor(m, cat, now)
        if decay < 0.15:
            gc_candidates += 1
    
    # 5. Pattern extraction quality
    from sb_search import build_word_network_from_memories
    wn = build_word_network_from_memories(active)
    pattern_count = len(wn.node_count) if hasattr(wn, 'node_count') else (len(wn._nodes) if hasattr(wn, '_nodes') else 0)
    
    # 6. Index integrity - check if word network is built
    index_intact = pattern_count > 0
    
    # 7. Legacy backpressure
    legacy = [m for m in memories if m.get("status") not in ("active", "deprecated", "superseded")]
    
    report = {
        "protocol": "T3_health_check",
        "timestamp": now.isoformat(),
        "scan_dimensions": 7,
        "total_items": total,
        "active": active_count,
        "deprecated": deprecated_count,
        "superseded": superseded_count,
        "conflicts": conflicts,
        "orphans": orphan_count,
        "gc_candidates": gc_candidates,
        "pattern_count": pattern_count,
        "index_intact": index_intact,
        "legacy_backpressure": len(legacy),
        "health_score": _compute_health_score(
            active_count, conflicts, orphan_count, gc_candidates, 
            deprecated_count, int(index_intact), len(legacy)
        ),
        "recommendation": _health_recommendation(
            gc_candidates, deprecated_count, conflicts, orphan_count
        )
    }
    
    return report


def _session_tip(session_n, mem_count):
    """Generate contextual tip for session start."""
    if session_n <= 1:
        return "Welcome! Super Brain is in cold start. Share information freely — it will learn from you."
    if mem_count < 15:
        return f"Warmup mode: {mem_count}/15 memories. Perception and storage active; reasoning will unlock soon."
    return f"Active mode: {mem_count} memories, {session_n} sessions. All cognitive modules online."


def _compute_health_score(active, conflicts, orphans, gc_candidates, deprecated, index_intact, legacy):
    """Compute a 0-100 health score."""
    score = 100
    score -= min(30, conflicts * 5)          # -5 per conflict, max -30
    score -= min(20, orphans * 3)            # -3 per orphan, max -20
    score -= min(20, gc_candidates * 2)      # -2 per GC candidate, max -20
    score -= min(10, deprecated * 1)         # -1 per deprecated, max -10
    score -= 15 if not index_intact else 0
    score -= min(5, legacy * 2)              # -2 per legacy, max -5
    return max(0, score)


def _health_recommendation(gc_count, deprecated_count, conflicts, orphans):
    """Generate health recommendations."""
    recs = []
    if gc_count > 10:
        recs.append(f"Run 'SB pipeline cleanup' to remove {gc_count} decayed items")
    if deprecated_count > 5:
        recs.append(f"{deprecated_count} deprecated items pending hard delete")
    if conflicts > 0:
        recs.append(f"{conflicts} temporal conflicts detected — review manually")
    if orphans > 3:
        recs.append(f"{orphans} orphan memories without graph edges")
    if not recs:
        recs.append("All systems nominal — no action needed")
    return recs


def get_health_dir():
    """Get health reports directory."""
    config = load_config()
    data_dir = config.get("data_dir", DEFAULT_DATA_DIR)
    h_dir = os.path.join(data_dir, "health")
    ensure_dir(h_dir)
    return h_dir  # v3.9.1: ensure_dir 返回 None，补 return
    return h_dir


def print_json(data):
    """Print data as formatted JSON."""
    print(json.dumps(data, ensure_ascii=False, indent=2))


def print_table(items, fields):
    """Print a list of dicts as a simple table."""
    if not items:
        print("(empty)")
        return
    # Calculate column widths
    widths = {}
    for field in fields:
        widths[field] = len(field)
        for item in items:
            val = str(item.get(field, ""))
            if len(val) > widths[field]:
                widths[field] = min(len(val), 60)
    # Print header
    header = " | ".join(field.ljust(widths[field]) for field in fields)
    print(header)
    print("-" * len(header))
    # Print rows
    for item in items:
        row = " | ".join(
            str(item.get(field, ""))[:60].ljust(widths[field])
            for field in fields
        )
        print(row)
