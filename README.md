# batch-rename

一个基于正则或通配符规则批量重命名文件/目录的命令行工具，支持 Dry-run 预览与冲突检测，避免误操作。

## 安装

```bash
pip install -e .
```

## 使用方法

```
rename <pattern> <replacement> [files...] [options]
```

## 选项

| 选项 | 说明 |
|------|------|
| `--regex` | 使用正则表达式模式 |
| `--dry-run` | 仅预览，不执行实际重命名 |
| `--recursive` | 递归处理子目录 |
| `--case-insensitive` | 大小写不敏感匹配 |
| `--undo` | 撤销上一次重命名操作 |
| `--overwrite` | 覆盖已存在的目标文件 |
| `--rename-conflict` | 自动重命名冲突文件 |

## 内置变量

在 replacement 中可以使用以下变量：

| 变量 | 说明 |
|------|------|
| `{n}` | 序号（从 1 开始，零填充宽度根据总数自动调整） |
| `{ext}` | 原文件扩展名（不含点） |
| `{base}` | 原文件名（不含扩展名） |
| `{date}` | 文件修改日期（格式：YYYYMMDD） |

## 正则表达式反向引用

使用 `--regex` 选项时，可以在 replacement 中使用反向引用：

- `$1`, `$2`, ... 或 `\1`, `\2`, ...

## 示例

### 1. 简单字符串替换

```bash
# 将所有 photo 替换为 image
rename photo image *.jpg
```

### 2. 使用正则表达式和反向引用

```bash
# 将 photo1.jpg 重命名为 image_01.jpg
rename 'photo(\d+)' 'image_$1' --regex *.jpg
```

### 3. 使用内置变量

```bash
# 添加序号前缀
rename '.*' 'img_{n}.{ext}' --regex *.jpg

# 保留原文件名，添加日期
rename '.*' '{base}_{date}.{ext}' --regex *.jpg
```

### 4. Dry-run 预览

```bash
rename photo image *.jpg --dry-run
```

### 5. 撤销操作

```bash
rename --undo
```

### 6. 冲突处理

```bash
# 自动重命名冲突文件
rename photo image *.jpg --rename-conflict

# 覆盖已存在文件
rename photo image *.jpg --overwrite
```

## 输出格式

```
OLD -> NEW
```

Dry-run 模式下会显示 `[DRY-RUN]` 前缀。

错误信息会输出到 stderr。
