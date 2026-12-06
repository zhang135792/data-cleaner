# -*- coding: utf-8 -*-
"""阶段 2 任务：用纯标准库写一个 CLI CSV 清洗脚本

用法：
    python clean.py -i 订单_原始.csv -o 订单_干净.csv --dedup

只依赖标准库：argparse / csv / sys。
目标不是功能多，而是把「编码 → 读写 → 容错」这条闭环跑通。
"""

import argparse
import csv
import sys

# b 放在引号前，表示这是字节串，里面存的是字节，不是普通文字字符串str。
# \x 表示后面用两个十六进制数字写一个字节。
UTF8_BOM = b"\xef\xbb\xbf"


# ---------------- 第 1 步：识别编码 ----------------

 #    << 是左移运算符。这里 1 << 20 等于 1 × 2²⁰
def detect_encoding(path, sample_size=1 << 20):
    """读文件开头一小段，判断是 utf-8、utf-8-sig 还是 gb18030。

    文件不存在 / 没权限时，open() 会直接抛 FileNotFoundError / PermissionError，
    交给 main() 的文件级异常处理，这里不吞掉。
    """

    # rb读二进制，读出来的是 字节bytes 类型，而不是 str 类型。
    with open(path, "rb") as f:
        raw = f.read(sample_size)
        # raw=b"(BOM符号+)字符串"

# startswith(...) 是 Python 字符串和字节串的方法，
# 意思是“是否以……开头”，结果是 True 或 False。

    has_bom = raw.startswith(UTF8_BOM)
    body = raw[len(UTF8_BOM):] if has_bom else raw
    # 切片，跳过 BOM 符号，body=b"字符串"

    # 只解码到最后一个换行，避免把一个汉字从中间劈开，造成误判
    cut = body.rfind(b"\n")
    # rfind():从右往左找第一个b"\n"(最后一个换行)，
    # 返回从0开始的正向下标！，找不到返回-1

    if cut != -1:
        body = body[:cut + 1]
        # cut + 1 是因为切片右边界不包含在结果里，要加 1 才能把换行符也保留。
        # 这样可以避免抽样刚好截断一个多字节汉字，导致后面的编码检查误判。

    # 尝试解码（还没到读取环节）
    for enc in ("utf-8", "gb18030"):
        try:
            body.decode(enc) #按照啥方式解码成文本（字符串）
        except UnicodeDecodeError:
            continue
        if enc == "utf-8" and has_bom:
            return "utf-8-sig" #返回给函数
        return enc
    
    # 否则抛异常
    raise ValueError(f"无法识别编码：{path}（已尝试 utf-8、gb18030）")


# ---------------- 第 2 步：清洗一行 ----------------
def clean_row(row):
    """清洗一行，返回新的 dict；坏行抛 ValueError，由调用方决定跳过。

    row 来自 csv.DictReader：
    - 正常：    {"订单号": " A01 ", "价格": "12.5"}
    - 列数不够：缺失字段的值是 None
    - 列数太多：多出的字段名是 None，值是多余的内容
    """
    cleaned = {}
    for key, value in row.items(): #row.items()是一行里的很多键值对元组
        if key is None:
            raise ValueError(f"这一行多出 {len(value)} 个字段")
        if value is None:
            raise ValueError(f"缺少字段「{key}」的值")
        
        # 这才是正事：给一行的值去空格
        cleaned[key] = value.strip()

    # 所有字段值都是"" = 空行，any("","") = False
    if not any(cleaned.values()):
        raise ValueError("空行")

    # 价格必须是数字。你的数据没有「价格」列时，这一步自动跳过。
    if "价格" in cleaned:
        try:
            float(cleaned["价格"])
        except ValueError:
            raise ValueError(f"价格不是数字：{cleaned['价格']!r}")
            # ！r 是 repr() 的缩写，打印出来带引号，便于区分空字符串和空格。

    return cleaned


# ---------------- 第 3 步：整文件处理 ----------------
def clean_file(src, dst, dedup=False): #默认不去重
    """读 src → 逐行清洗 → 写 dst，返回 (统计, 实际编码)。

    全程逐行读写，内存里同时只有一行；
    唯一的例外是去重用的 seen 集合，它只存每行的值元组。
    """
    # 得到编码
    enc = detect_encoding(src)
    # 字典适合做统计
    stats = {"读取": 0, "保留": 0, "跳过": 0, "重复": 0}
    seen = set() #集合去重

# 先把表头读写了
    with open(src, encoding=enc, newline="") as fin, \
         open(dst, "w", encoding="utf-8-sig", newline="") as fout:

        reader = csv.DictReader(fin)
        if not reader.fieldnames:
            raise ValueError("文件是空的，连表头都没有")

        writer = csv.DictWriter(fout, fieldnames=reader.fieldnames)
        writer.writeheader()

        # reader.line_num 是文件里的真实行号，表头算第 1 行
        for row in reader:
            lineno = reader.line_num
            stats["读取"] += 1

            try:                                  # 第 1 层：行级容错被捕获
                cleaned = clean_row(row)
            except Exception as e:     #捕获异常
                stats["跳过"] += 1
                print(f"第 {lineno} 行：{e}", file=sys.stderr)
                continue
                # file参数指定输出到错误输出流，显示在终端
                # 而不是sys.stdout（默认普通输出）。

            if dedup:                             # 对整行去重
                val = tuple(cleaned.values())
                if val in seen:
                    stats["重复"] += 1
                    continue
                seen.add(val) #跳过就不add了，这就是写在后面的原因

            writer.writerow(cleaned) #最后写进去干净的
            stats["保留"] += 1

    return stats, enc


# ---------------- 第 4 步：命令行入口 ----------------
    #定义命令行参数。 argv:命令行参数列表
def main(argv=None): 
    # 参数解析器parser
    parser = argparse.ArgumentParser(description="纯标准库 CSV 清洗脚本")
    parser.add_argument("-i", "--input", required=True, help="输入文件，例如 订单_原始.csv")
    parser.add_argument("-o", "--output", required=True, help="输出文件，例如 订单_干净.csv")
    parser.add_argument("--dedup", action="store_true", help="按整行去重")
    args = parser.parse_args(argv) #读取解析

    try:                                          # 第 3 层：程序级兜底
        stats, enc = clean_file(args.input, args.output, args.dedup)
    except FileNotFoundError:
        print(f"找不到文件：{args.input}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"没有权限读写：{args.input} / {args.output}", file=sys.stderr)
        return 1
    except UnicodeDecodeError as e:
        print(f"读到一半编码出错，文件可能是混合编码：{e}", file=sys.stderr)
        return 1
    except ValueError as e: #上面的ValueError被捕获
        print(f"处理失败：{e}", file=sys.stderr)
        return 1
    except Exception as e:                        # 最后一道：不让程序闪退
        print(f"未预料的错误：{e}", file=sys.stderr)
        return 1

    print(f"完成：输入编码 {enc}")
    print(f"读取 {stats['读取']} 行，保留 {stats['保留']} 行，"
          f"跳过 {stats['跳过']} 行，重复 {stats['重复']} 行")
    print(f"输出：{args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main()) #先运行main(),看返回的是0吗，是0就退出了（成功）。
                     #1的话：程序结束，并向操作系统报告“失败”（退出码 1）。
    


"""
-i 和 --input 是同一个选项的短写和长写。
required=True 表示必须提供的参数。

action="store_true" 表示这个选项是一个布尔开关，用户提供了就为 True，否则为 False。
help 是用户查看命令帮助时显示的说明。

【argument:参数,parse解析】
1.argparse 是 Python 用来处理命令行参数的标准库。
  ArgumentParser() 会创建一个解析器对象，赋值给变量 parser。
2.add_argument() 方法用来定义命令行参数的名称、类型、是否必须、帮助信息等。
  运行:python clean.py --help
  解析器就会把这些 help 说明列出来。
3.args=parser.parse_args() :
  如python clean.py -i 原始.csv -o 干净.csv --dedup
  -i会被解析为 args.input，值是 原始.csv（默认参数后面一个为配对的值）
  -o会被解析为 args.output，值是 干净.csv（默认参数后面一个为配对的值）
  -- 完整参数 : args.完整参数 ——————>>>默认的
4.报错会被main()的try except捕获，打印到终端，并返回1，表示失败。  
"""