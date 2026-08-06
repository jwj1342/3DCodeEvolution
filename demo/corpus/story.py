"""演化剧本：猫狗二分类项目的 22 个 commit 演化史（DEMO.md §2.5）。

每个 STEP 是一次有意图的变更：
  msg      commit message
  day      距项目起点的天数（同一天可有多个 commit）
  files    {路径: 完整文件内容}（写入/覆盖）
  remove   要删除的路径列表
  extra    附加的轨迹事件（在自动生成的 read/write/exec 之外）

叙事主线（与演示脚本对应）：
  M1  c01-c05  项目骨架：data/model/loss/train
  M2  c06-c08  loss 引入 label smoothing 的 fp16 NaN bug，
               先走弯路（降 lr 无效），再以 clamp 修复并留下历史约定
  M3  c09-c14  backbone 换成 ViT
  M4  c15-c17  loss 重设计（focal），保留 clamp 约定，修 gamma 下溢
  M5  c18-c22  评测脚本、数据增强（引入并修复一次回归）、断点续训

关键伏笔：loss.py 的 bug-fix 链（c06 引入 → c07 错误修复 → c08 正确修复
→ c15/c16 重构保留约定 → c17 再修）是第三幕查询要点亮的通路。
"""

# ---------------------------------------------------------------- 文件版本库

README_V1 = """# CatDog Classifier

猫狗二分类玩具项目，用于 TAC-Graph 概念演示。

## 结构
- `data.py`   数据加载
- `model.py`  模型定义
- `loss.py`   损失函数
- `train.py`  训练入口
"""

README_V2 = README_V1 + """
## Backbone
自 v0.2 起默认 backbone 为 ViT（见 `vit.py`），SimpleCNN 保留作对照。
"""

DATA_V1 = '''"""Dataset loading for cat-dog classification."""
from pathlib import Path

from torch.utils.data import DataLoader
from torchvision import datasets, transforms

IMG_SIZE = 128


def make_transforms():
    return transforms.Compose([
        transforms.Resize((IMG_SIZE, IMG_SIZE)),
        transforms.ToTensor(),
    ])


def make_loaders(root="data/", batch_size=32):
    train = datasets.ImageFolder(Path(root) / "train", make_transforms())
    val = datasets.ImageFolder(Path(root) / "val", make_transforms())
    return (DataLoader(train, batch_size, shuffle=True),
            DataLoader(val, batch_size))
'''

DATA_V2 = '''"""Dataset loading for cat-dog classification."""
from pathlib import Path

from torch.utils.data import DataLoader
from torchvision import datasets, transforms

IMG_SIZE = 128


def make_transforms(train=True):
    aug = [
        transforms.RandomHorizontalFlip(),
        transforms.ColorJitter(0.2, 0.2),
        transforms.RandomRotation(10),
    ] if train else []
    return transforms.Compose([
        transforms.Resize((IMG_SIZE, IMG_SIZE)),
        *aug,
        transforms.ToTensor(),
    ])


def make_loaders(root="data/", batch_size=32):
    train = datasets.ImageFolder(Path(root) / "train", make_transforms())
    # BUG: val 也用了训练态增强
    val = datasets.ImageFolder(Path(root) / "val", make_transforms())
    return (DataLoader(train, batch_size, shuffle=True),
            DataLoader(val, batch_size))
'''

DATA_V3 = DATA_V2.replace(
    '''    train = datasets.ImageFolder(Path(root) / "train", make_transforms())
    # BUG: val 也用了训练态增强
    val = datasets.ImageFolder(Path(root) / "val", make_transforms())''',
    '''    train = datasets.ImageFolder(Path(root) / "train", make_transforms(train=True))
    val = datasets.ImageFolder(Path(root) / "val", make_transforms(train=False))''')

MODEL_V1 = '''"""SimpleCNN baseline for cat-dog classification."""
import torch.nn as nn


class SimpleCNN(nn.Module):
    def __init__(self, num_classes=2):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(3, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(64, 128, 3, padding=1), nn.ReLU(),
            nn.AdaptiveAvgPool2d(1),
        )
        self.head = nn.Linear(128, num_classes)

    def forward(self, x):
        return self.head(self.features(x).flatten(1))


def build_model(num_classes=2):
    return SimpleCNN(num_classes)
'''

MODEL_V2 = '''"""Model factory: ViT backbone (default) or SimpleCNN baseline."""
import torch.nn as nn

from vit import VisionTransformer


class SimpleCNN(nn.Module):
    def __init__(self, num_classes=2):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(3, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(64, 128, 3, padding=1), nn.ReLU(),
            nn.AdaptiveAvgPool2d(1),
        )
        self.head = nn.Linear(128, num_classes)

    def forward(self, x):
        return self.head(self.features(x).flatten(1))


def build_model(num_classes=2, backbone="vit"):
    if backbone == "vit":
        return VisionTransformer(num_classes=num_classes)
    return SimpleCNN(num_classes)
'''

VIT_V1 = '''"""Minimal Vision Transformer backbone."""
import torch
import torch.nn as nn


class VisionTransformer(nn.Module):
    def __init__(self, img_size=128, patch=16, dim=192, depth=6,
                 heads=3, num_classes=2):
        super().__init__()
        n_patches = (img_size // patch) ** 2
        self.patch_embed = nn.Conv2d(3, dim, patch, stride=patch)
        self.cls = nn.Parameter(torch.zeros(1, 1, dim))
        self.pos = nn.Parameter(torch.zeros(1, n_patches + 1, dim))
        layer = nn.TransformerEncoderLayer(dim, heads, dim * 4,
                                           batch_first=True)
        self.encoder = nn.TransformerEncoder(layer, depth)
        self.head = nn.Linear(dim, num_classes)

    def forward(self, x):
        x = self.patch_embed(x).flatten(2).transpose(1, 2)
        cls = self.cls.expand(x.size(0), -1, -1)
        x = torch.cat([cls, x], dim=1) + self.pos
        return self.head(self.encoder(x)[:, 0])
'''

LOSS_V1 = '''"""Loss functions for cat-dog classification."""
import torch.nn.functional as F


def classification_loss(logits, targets):
    """Plain cross-entropy."""
    return F.cross_entropy(logits, targets)
'''

# c06：引入 label smoothing，埋下 fp16 下 log_softmax -inf → NaN 的 bug
LOSS_V2 = '''"""Loss functions for cat-dog classification."""
import torch
import torch.nn.functional as F

SMOOTHING = 0.1


def classification_loss(logits, targets, smoothing=SMOOTHING):
    """Cross-entropy with label smoothing."""
    n = logits.size(-1)
    log_probs = F.log_softmax(logits, dim=-1)
    true_dist = torch.full_like(log_probs, smoothing / (n - 1))
    true_dist.scatter_(1, targets.unsqueeze(1), 1.0 - smoothing)
    return -(true_dist * log_probs).sum(dim=-1).mean()
'''

# c08：正确修复 —— clamp 掉 -inf，并留下"历史约定"注释
LOSS_V3 = LOSS_V2.replace(
    "    log_probs = F.log_softmax(logits, dim=-1)",
    "    log_probs = F.log_softmax(logits, dim=-1)\n"
    "    # do not remove: fp16 下 log_softmax 会出 -inf，训练中期 loss 变 NaN\n"
    "    # （2025-11-12 事故，详见该行的 blame 记录）\n"
    "    log_probs = log_probs.clamp(min=-100.0)")

# c15：加 focal loss，保留 clamp 约定
LOSS_V4 = '''"""Loss functions for cat-dog classification."""
import torch
import torch.nn.functional as F

SMOOTHING = 0.1


def smoothed_ce(logits, targets, smoothing=SMOOTHING):
    """Cross-entropy with label smoothing."""
    n = logits.size(-1)
    log_probs = F.log_softmax(logits, dim=-1)
    # do not remove: fp16 下 log_softmax 会出 -inf，训练中期 loss 变 NaN
    # （2025-11-12 事故，详见该行的 blame 记录）
    log_probs = log_probs.clamp(min=-100.0)
    true_dist = torch.full_like(log_probs, smoothing / (n - 1))
    true_dist.scatter_(1, targets.unsqueeze(1), 1.0 - smoothing)
    return -(true_dist * log_probs).sum(dim=-1).mean()


def focal_loss(logits, targets, gamma=2.0):
    """Focal loss for class imbalance."""
    log_probs = F.log_softmax(logits, dim=-1)
    probs = log_probs.exp()
    pt = probs.gather(1, targets.unsqueeze(1)).squeeze(1)
    return -((1 - pt) ** gamma
             * log_probs.gather(1, targets.unsqueeze(1)).squeeze(1)).mean()


def classification_loss(logits, targets, kind="smoothed_ce"):
    if kind == "focal":
        return focal_loss(logits, targets)
    return smoothed_ce(logits, targets)
'''

# c16：统一接口（从 config 读 kind）
LOSS_V5 = LOSS_V4.replace(
    'def classification_loss(logits, targets, kind="smoothed_ce"):',
    'from config import LOSS_KIND\n\n\n'
    'def classification_loss(logits, targets, kind=None):\n'
    '    kind = kind or LOSS_KIND').replace(
    '    if kind == "focal":\n        return focal_loss(logits, targets)\n'
    '    return smoothed_ce(logits, targets)',
    '    if kind == "focal":\n        return focal_loss(logits, targets)\n'
    '    return smoothed_ce(logits, targets)')

# c17：修 focal 的 gamma 下溢（(1-pt)**gamma 在 fp16 下下溢为 0）
LOSS_V6 = LOSS_V5.replace(
    "    pt = probs.gather(1, targets.unsqueeze(1)).squeeze(1)",
    "    pt = probs.gather(1, targets.unsqueeze(1)).squeeze(1)\n"
    "    # fp16 下 (1-pt)**gamma 会下溢，先夹住 pt\n"
    "    pt = pt.clamp(max=1 - 1e-4)")

TRAIN_V1 = '''"""Training entry point."""
import torch

from data import make_loaders
from loss import classification_loss
from model import build_model

LR = 1e-3
EPOCHS = 10


def train():
    model = build_model()
    opt = torch.optim.Adam(model.parameters(), lr=LR)
    train_loader, val_loader = make_loaders()
    for epoch in range(EPOCHS):
        for x, y in train_loader:
            opt.zero_grad()
            loss = classification_loss(model(x), y)
            loss.backward()
            opt.step()
        print(f"epoch {epoch} loss {loss.item():.4f}")


if __name__ == "__main__":
    train()
'''

# c07：走弯路 —— 以为是 lr 问题，降 lr（并没有修好 NaN）
TRAIN_V2 = TRAIN_V1.replace(
    "LR = 1e-3",
    "# smoothing 上线后训练中期发散，先降 lr 观察（未根治，见 loss.py 后续修复）\nLR = 3e-4")

# c12：ViT 需要 warmup 与更小的 lr
TRAIN_V3 = '''"""Training entry point."""
import torch

from config import EPOCHS, LR, WARMUP_STEPS
from data import make_loaders
from loss import classification_loss
from model import build_model


def lr_at(step):
    if step < WARMUP_STEPS:
        return LR * step / WARMUP_STEPS
    return LR


def train():
    model = build_model(backbone="vit")
    opt = torch.optim.AdamW(model.parameters(), lr=LR)
    train_loader, val_loader = make_loaders()
    step = 0
    for epoch in range(EPOCHS):
        for x, y in train_loader:
            for g in opt.param_groups:
                g["lr"] = lr_at(step)
            opt.zero_grad()
            loss = classification_loss(model(x), y)
            loss.backward()
            opt.step()
            step += 1
        print(f"epoch {epoch} loss {loss.item():.4f}")


if __name__ == "__main__":
    train()
'''

# c13：梯度裁剪
TRAIN_V4 = TRAIN_V3.replace(
    "            loss.backward()\n            opt.step()",
    "            loss.backward()\n"
    "            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)\n"
    "            opt.step()")

# c21：断点续训
TRAIN_V5 = TRAIN_V4.replace(
    '''def train():
    model = build_model(backbone="vit")''',
    '''CKPT = "checkpoint.pt"


def save_ckpt(model, opt, epoch):
    torch.save({"model": model.state_dict(),
                "opt": opt.state_dict(), "epoch": epoch}, CKPT)


def train():
    model = build_model(backbone="vit")''').replace(
    '        print(f"epoch {epoch} loss {loss.item():.4f}")',
    '        save_ckpt(model, opt, epoch)\n'
    '        print(f"epoch {epoch} loss {loss.item():.4f}")')

CONFIG_V1 = '''"""Project-wide configuration."""
LR = 3e-4
EPOCHS = 10
BATCH_SIZE = 32
'''

CONFIG_V2 = '''"""Project-wide configuration."""
LR = 1e-4          # ViT 比 CNN 需要更小的 lr
EPOCHS = 20
BATCH_SIZE = 32
WARMUP_STEPS = 500
'''

CONFIG_V3 = CONFIG_V2 + 'LOSS_KIND = "focal"\n'

EVAL_V1 = '''"""Evaluation script."""
import torch

from data import make_loaders
from model import build_model


@torch.no_grad()
def evaluate(ckpt="checkpoint.pt"):
    model = build_model(backbone="vit")
    state = torch.load(ckpt, map_location="cpu")
    model.load_state_dict(state["model"])
    model.eval()
    _, val_loader = make_loaders()
    correct = total = 0
    for x, y in val_loader:
        correct += (model(x).argmax(-1) == y).sum().item()
        total += y.numel()
    print(f"val acc {correct / total:.4f}")


if __name__ == "__main__":
    evaluate()
'''

REQS_V1 = "torch==2.4.0\ntorchvision==0.19.0\n"

# ------------------------------------------------------------------- 剧本

STEPS = [
    dict(msg="init: project skeleton and README", day=0,
         files={"README.md": README_V1}),
    dict(msg="feat(data): dataset loading pipeline", day=1,
         files={"data.py": DATA_V1}),
    dict(msg="feat(model): SimpleCNN baseline", day=2,
         files={"model.py": MODEL_V1}),
    dict(msg="feat(loss): cross-entropy wrapper", day=2,
         files={"loss.py": LOSS_V1}),
    dict(msg="feat(train): basic training loop", day=3,
         files={"train.py": TRAIN_V1}),

    dict(msg="feat(loss): add label smoothing", day=8,
         files={"loss.py": LOSS_V2},
         note="埋 bug：fp16 下 log_softmax 产生 -inf，loss 变 NaN"),
    dict(msg="fix(train): lower lr, training diverges after smoothing", day=9,
         files={"train.py": TRAIN_V2},
         note="错误的修复：把 NaN 归因为 lr，降 lr 并未根治",
         extra=[("exec", "train.py", "python train.py  # epoch 6: loss=nan"),
                ("think", "train.py", "loss 变 NaN，猜测是 lr 过大导致发散")]),
    dict(msg="fix(loss): clamp log-probs, NaN under fp16 (incident 2025-11-12)",
         day=9, files={"loss.py": LOSS_V3},
         note="正确修复：clamp 掉 -inf，留下 do-not-remove 历史约定",
         extra=[("exec", "loss.py", "python -m pytest tests/ -k loss -q  # passed"),
                ("think", "loss.py", "根因是 log_softmax 在 fp16 出 -inf，与 lr 无关")]),

    dict(msg="chore: introduce config.py", day=12,
         files={"config.py": CONFIG_V1}),
    dict(msg="feat(vit): minimal Vision Transformer backbone", day=15,
         files={"vit.py": VIT_V1},
         note="里程碑：backbone 换 ViT"),
    dict(msg="refactor(model): factory delegates to ViT backbone", day=15,
         files={"model.py": MODEL_V2}),
    dict(msg="fix(train): ViT needs smaller lr and warmup", day=16,
         files={"train.py": TRAIN_V3, "config.py": CONFIG_V2},
         extra=[("exec", "train.py", "python train.py  # loss 不降，怀疑 lr")]),
    dict(msg="feat(train): gradient clipping", day=17,
         files={"train.py": TRAIN_V4}),
    dict(msg="docs: update README for ViT backbone", day=17,
         files={"README.md": README_V2}),

    dict(msg="feat(loss): focal loss for class imbalance", day=22,
         files={"loss.py": LOSS_V4},
         note="里程碑：loss 重设计，保留 clamp 约定"),
    dict(msg="refactor(loss): unify loss interface via config", day=23,
         files={"loss.py": LOSS_V5, "config.py": CONFIG_V3}),
    dict(msg="fix(loss): focal gamma underflow in fp16", day=24,
         files={"loss.py": LOSS_V6},
         extra=[("exec", "train.py", "python train.py  # focal loss 恒为 0"),
                ("think", "loss.py", "(1-pt)**gamma 在 fp16 下下溢")]),

    dict(msg="feat(eval): evaluation script", day=28,
         files={"eval.py": EVAL_V1}),
    dict(msg="feat(data): training-time augmentation", day=30,
         files={"data.py": DATA_V2},
         note="埋回归：val 集也被套了训练态增强"),
    dict(msg="fix(data): val loader must not use train augmentation", day=31,
         files={"data.py": DATA_V3},
         extra=[("exec", "eval.py", "python eval.py  # val acc 掉了 7 个点"),
                ("think", "data.py", "回归：val transforms 带了随机增强")]),
    dict(msg="feat(train): checkpoint save and resume", day=33,
         files={"train.py": TRAIN_V5}),
    dict(msg="chore: pin requirements", day=34,
         files={"requirements.txt": REQS_V1}),
]

# ---------------------------------------------------- 第三幕的两条任务轨迹
#
# 任务：焦点损失上线后，混合精度训练再次出现 NaN。
# 真实根因（剧本设定）：focal_loss 分支里 log_probs 没有沿用 clamp 约定。
# Baseline agent 重演了 c07 的历史弯路（降 lr）；TAC-Graph agent 通过
# 一条查询拿到 loss.py 的 bug-fix 链与既往失败尝试，直接改对了文件。
#
# 事件字段：t 相对秒；action ∈ read/search/write/exec/think/query/result/done
# tokens 为该动作注入上下文窗口的 token 数（用于窗口占用条）。

TASK = dict(
    title="任务：修复混合精度训练中 loss 再次出现 NaN 的问题",
    issue="focal loss 上线后，fp16 训练到第 3 个 epoch loss 变为 NaN。",
    window=40_000,
)

BASELINE_EVENTS = [
    (0,   "think",  None,        "先看项目结构，找和 loss/NaN 相关的代码", 300),
    (18,  "read",   "README.md", "读 README 了解项目布局", 900),
    (40,  "search", None,        "grep -rn 'nan' .  （无结果）", 400),
    (66,  "search", None,        "grep -rn 'loss' . 命中 5 个文件", 700),
    (92,  "read",   "train.py",  "读 train.py 全文", 2600),
    (150, "read",   "model.py",  "读 model.py 全文", 2200),
    (208, "read",   "vit.py",    "读 vit.py 全文（怀疑 attention 溢出）", 2800),
    (270, "think",  None,        "ViT + fp16，猜测是 lr 过大导致发散", 350),
    (300, "read",   "config.py", "读 config.py 看 lr", 600),
    (330, "write",  "config.py", "把 LR 从 1e-4 降到 3e-5（重演了 c07 的弯路）", 900),
    (360, "exec",   "train.py",  "python train.py  # epoch 3: loss=nan 依旧", 1800),
    (420, "think",  None,        "降 lr 无效。重新读一遍 train 和 data", 350),
    (447, "read",   "train.py",  "再读 train.py（第二次）", 2600),
    (505, "read",   "data.py",   "读 data.py（怀疑脏数据）", 2100),
    (560, "search", None,        "grep -n 'float16\\|autocast' .", 500),
    (590, "read",   "loss.py",   "读 loss.py 全文", 2400),
    (650, "think",  None,        "看到 clamp 注释，但不清楚为什么在这里、能不能动", 400),
    (680, "write",  "train.py",  "在训练循环加 loss 的 isnan 跳过（掩盖症状）", 1100),
    (716, "exec",   "train.py",  "python train.py  # 不再崩溃但 acc 掉 9 个点", 1800),
    (780, "read",   "loss.py",   "再读 loss.py（第二次）", 2400),
    (840, "write",  "loss.py",   "把 smoothed_ce 的 clamp 阈值改成 -50（改错分支）", 1000),
    (876, "exec",   "train.py",  "python train.py  # epoch 3: loss=nan", 1800),
    (940, "done",   None,        "失败：NaN 未根治，还引入了 acc 回归", 0),
]

TACGRAPH_EVENTS = [
    (0,   "think",  None,
     "NaN + fp16 + loss，先查 loss.py 的演进历史与既往尝试", 300),
    (16,  "query",  "loss.py",
     "Query(Target=loss.py, History=Past_5_BugFixes, Agent_Trace=Failed_Attempts)",
     650, "q1"),
    (30,  "result", "loss.py",
     "结构化返回：c06 引入 smoothing bug；c07 降 lr（失败尝试）；"
     "c08 clamp 修复并立约定；c15 新增 focal 分支未沿用 clamp", 1900),
    (52,  "think",  None,
     "focal_loss 的 log_probs 没有 clamp，正是 c08 修过的同类问题", 350),
    (70,  "read",   "loss.py",  "只读 loss.py 的 focal_loss 函数（片段）", 800),
    (100, "write",  "loss.py",  "给 focal 分支的 log_probs 补上 clamp（沿用约定）", 950),
    (130, "exec",   "train.py", "python train.py  # 20 epoch 无 NaN，acc 持平", 1800),
    (160, "done",   None,       "成功：一条查询替代对侧十余次读文件与 grep，改对了分支", 0),
]
