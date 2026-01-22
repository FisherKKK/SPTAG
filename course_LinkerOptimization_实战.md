# 链接优化详解

## 课程目标

通过本课程，你将：
1. 深入理解链接过程
2. 掌握链接优化技术
3. 学习解决链接问题
4. 实战：优化SPTAG链接配置

## 一、链接基础

### 1.1 编译与链接的区别

```bash
#!/bin/bash
# compile_vs_link.sh

echo "Understanding Compile vs Link"
echo "=============================="
echo ""

# 创建示例程序
cat > lib1.cpp << 'EOF'
#include <iostream>

void function1() {
    std::cout << "Function 1 from lib1" << std::endl;
}

void function2();  // 声明，定义在lib2

void call_function2() {
    function2();  // 调用lib2的函数
}
EOF

cat > lib2.cpp << 'EOF'
#include <iostream>

void function2() {
    std::cout << "Function 2 from lib2" << std::endl;
}
EOF

cat > main.cpp << 'EOF'
void function1();
void call_function2();

int main() {
    function1();
    call_function2();
    return 0;
}
EOF

echo "=== Step 1: Compile Only (.cpp → .o) ==="
echo ""

# 只编译，不链接
g++ -c lib1.cpp -o lib1.o -v
echo ""
echo "Generated: lib1.o (object file)"
echo ""
echo "Object file contents:"
nm -C lib1.o

/*
编译步骤说明:
1. 预处理 (.cpp → .i)
   - 处理 #include, #define
   - 展开宏
2. 编译 (.i → .s)
   - 生成汇编代码
3. 汇编 (.s → .o)
   - 生成目标文件
   - 包含机器码和符号表
4. 链接 (.o → executable)
   - 解析符号引用
   - 合并代码段和数据段
   - 重定位地址

object文件内容:
- 机器码（二进制指令）
- 符号表（函数名、变量名）
- 重定位表（需要解析的符号）
- 调试信息（如果用-g编译）
*/

echo ""
echo "=== Step 2: Link Multiple Object Files ==="
echo ""

# 编译所有文件
g++ -c lib1.cpp lib2.cpp main.cpp

# 查看每个.o文件的符号
echo "Symbols in lib1.o:"
nm -C lib1.o | grep " T "
echo ""

echo "Symbols in lib2.o:"
nm -C lib2.o | grep " T "
echo ""

echo "Symbols in main.o:"
nm -C main.o | grep " U "  # U = undefined (需要链接)
echo ""

/*
符号类型:
T: Text segment (代码)
U: Undefined (未定义，需要链接)
D: Data segment (已初始化数据)
B: BSS segment (未初始化数据)
W: Weak symbol
*/

echo "=== Step 3: Linking ==="
echo ""

# 链接（顺序很重要！）
echo "Correct order (dependencies before dependents):"
g++ -o program_correct main.o lib1.o lib2.o -v 2>&1 | grep "collect"
echo ""
echo "Success! Run:"
./program_correct

echo ""
echo "Incorrect order (will fail):"
g++ -o program_wrong main.o lib2.o lib1.o 2>&1 || true

/*
链接顺序规则:
1. 从左到右扫描
2. 记录未定义的符号
3. 当遇到库时，解析当前未定义的符号
4. 已扫描的库不会回溯

正确顺序:
- 主程序
- 依赖它的库
- 依赖的依赖

例: main.o → lib1.o → lib2.o
- main.o需要function1 (在lib1.o)
- lib1.o需要function2 (在lib2.o)
*/

echo ""
echo "=== Step 4: Static vs Dynamic Linking ==="
echo ""

# 静态链接
echo "Static linking:"
g++ -o program_static main.o lib1.o lib2.o -static-libstdc++ -static-libgcc
ldd program_static 2>&1 || echo "Static: Not a dynamic executable"
echo "Size: $(ls -k program_static | awk '{print $1}') KB"
echo ""

# 动态链接
echo "Dynamic linking:"
g++ -o program_dynamic main.o lib1.o lib2.o
ldd program_dynamic
echo "Size: $(ls -k program_dynamic | awk '{print $1}') KB"
echo ""

/*
静态 vs 动态链接:

静态链接:
- 所有代码包含在可执行文件中
- 优点: 无依赖，可移植
- 缺点: 体积大，无法更新库

动态链接:
- 运行时加载共享库
- 优点: 体积小，可独立更新库
- 缺点: 依赖库版本

选择:
- 容器化: 静态
- 传统部署: 动态
- 嵌入式: 静态
*/

# 清理
rm -f *.o program_* lib*.a
```

### 1.2 链接脚本基础

```bash
#!/bin/bash
# linker_script.sh

echo "Linker Script Basics"
echo "===================="
echo ""

# 创建测试程序
cat > sections.cpp << 'EOF'
#include <iostream>

// 读写段
int initialized = 42;
const int const_initialized = 100;

// BSS段（未初始化）
int uninitialized;
int array[10000];

// 代码段
void function() {
    std::cout << "Function in text segment" << std::endl;
}

// 只读数据段
const char* string = "Hello, World!";

int main() {
    function();
    uninitialized = 10;
    return 0;
}
EOF

echo "=== Compiling and Analyzing Sections ==="
echo ""

g++ -c sections.cpp -o sections.o

echo "Section headers:"
readelf -S sections.o

/*
段类型说明:
1. .text: 代码段（可执行）
2. .data: 已初始化数据
3. .bss: 未初始化数据（不占文件空间）
4. .rodata: 只读数据
5. .comment: 编译器版本信息
6. .debug_*: 调试信息

标志:
ALLOC: 分配内存
EXECUTE_INSTR: 可执行
WRITE: 可写
READONLY: 只读
*/

echo ""
echo "=== Symbol Table by Section ==="
nm -C sections.o

echo ""
echo "=== Default Linker Script ==="
echo ""
g++ -Wl,--verbose sections.cpp -o sections 2>&1 | grep -A 100 "Linker script"

/*
默认链接脚本结构:
1. ENTRY(entry_point)  // 入口点
2. SECTIONS
   {
   . = 0x400000;        // 起始地址
   .text : { *(.text) }
   .rodata : { *(.rodata) }
   .data : { *(.data) }
   .bss : { *(.bss) }
   }
*/

# 自定义链接脚本
cat > custom.ld << 'EOF'
ENTRY(main)

SECTIONS
{
    /* 代码段 */
    . = 0x10000;
    .text : {
        *(.text)
    }

    /* 只读数据 */
    . = 0x20000;
    .rodata : {
        *(.rodata)
    }

    /* 读写数据 */
    . = 0x30000;
    .data : {
        *(.data)
    }

    /* BSS */
    . = 0x40000;
    .bss : {
        *(.bss)
    }

    /* 自定义段 */
    .custom 0x50000 : {
        *(.custom)
    }
}
EOF

echo ""
echo "=== Using Custom Linker Script ==="
echo ""

g++ -T custom.ld sections.cpp -o sections_custom
readelf -S sections_custom | grep -E "\.text|\.data|\.bss|\.custom"

# 清理
rm -f sections.o sections sections_custom
```

## 二、链接时优化(LTO)

### 2.1 LTO深度解析

```bash
#!/bin/bash
# lto_detailed.sh

echo "Link-Time Optimization (LTO) Deep Dive"
echo "======================================"
echo ""

# 创建跨文件优化示例
cat > math_functions.cpp << 'EOF'
// 简单的函数，适合内联
double add(double a, double b) {
    return a + b;
}

double multiply(double a, double b) {
    return a * b;
}
EOF

cat > compute.cpp << 'EOF'
#include <iostream>
#include <vector>

// 声明外部函数
double add(double a, double b);
double multiply(double a, double b);

// 使用这些函数
double compute(double x, double y, double z) {
    // 如果没有LTO，这些是函数调用
    // 有LTO，可以被内联
    double temp1 = add(x, y);
    double temp2 = multiply(temp1, z);
    return add(temp2, 1.0);
}

int main() {
    std::vector<double> data(1000);
    for (int i = 0; i < 1000; ++i) {
        data[i] = compute(i, i+1, i+2);
    }

    double sum = 0;
    for (double x : data) {
        sum += x;
    }

    std::cout << "Sum: " << sum << std::endl;
    return 0;
}
EOF

echo "=== Comparing Assembly Output ==="
echo ""

# 1. 无优化
echo "1. No LTO:"
g++ -O0 -c math_functions.cpp compute.cpp
g++ -o no_lto math_functions.o compute.o
objdump -d no_lto | grep -A 20 "compute>" | head -30

/*
无优化时的汇编（示例）:
compute():
  push   %rbp
  mov    %rsp,%rbp
  sub    $0x10,%rsp
  mov    %rdi,-0x8(%rbp)
  mov    %rsi,-0x10(%rbp)
  mov    %rdx,-0x18(%rbp)
  mov    -0x8(%rbp),%rdi
  mov    -0x10(%rbp),%rsi
  call   add          ; 函数调用
  movsd  %xmm0,-0x20(%rbp)
  mov    -0x20(%rbp),%xmm0
  movsd  -0x18(%rbp),%xmm1
  movapd %xmm1,%xmm1
  movapd %xmm0,%xmm0
  call   multiply     ; 又一个函数调用
  ...
*/

echo ""
echo "2. With LTO:"
g++ -O2 -flto math_functions.cpp compute.cpp -o with_lto
objdump -d with_lto | grep -A 20 "compute>" | head -30

/*
有LTO时的汇编（示例）:
compute():
  movsd  %xmm0,-0x8(%rsp)
  movapd %xmm1,%xmm0
  addsd  %xmm0,%xmm0
  movapd %xmm2,%xmm1
  mulsd  %xmm0,%xmm1
  movsd  -0x8(%rsp),%xmm0
  addsd  %xmm1,%xmm0
  addsd  %xmm0,%xmm0
  ret

LTO效果:
- add和multiply都被内联
- 消除了函数调用开销
- 编译器可以看到全部代码进行优化
*/

echo ""
echo "=== LTO Workflow ==="
echo ""

# LTO第一步: 生成GIMPLE字节码
echo "Step 1: Generate GIMPLE bytecode"
g++ -O2 -flto -c math_functions.cpp -o math_functions.o
g++ -O2 -flto -c compute.cpp -o compute.o

echo "Object file size (with LTO bytecode):"
ls -lh math_functions.o compute.o | awk '{print $5, $9}'

echo ""
echo "Step 2: Link with optimization"
g++ -O2 -flto math_functions.o compute.o -o lto_program

/*
LTO工作流程:
1. 编译阶段:
   - 生成GIMPLE字节码而非机器码
   - 保存所有中间表示
   - 文件更大（包含优化信息）

2. 链接阶段:
   - 所有编译单元一起优化
   - 跨文件内联
   - 全局死代码消除
   - 更好的寄存器分配

3. 最终输出:
   - 优化后的机器码
   - 更小的代码（死代码消除）
   - 更快的代码（内联+优化）
*/

echo ""
echo "=== Analyzing LTO Effect ==="
echo ""

# 查看优化报告
echo "LTO optimization report:"
g++ -O2 -flto -Rpass=inline -Rpass-missed=inline \
    math_functions.cpp compute.cpp -o lto_report 2>&1 | \
    grep "remark:" | head -10

/*
可能的输出:
math_functions.cpp:3:5: remark: 'add' inlined into 'compute' [-Rpass=inline]
math_functions.cpp:7:5: remark: 'multiply' inlined into 'compute' [-Rpass=inline]

这显示哪些函数被内联
*/

echo ""
echo "=== Performance Comparison ==="
echo ""

for mode in "No LTO:-O2" "LTO:-O2 -flto"; do
    IFS=':' read -r name opts <<< "$mode"

    echo "${name}:"
    g++ ${opts} math_functions.cpp compute.cpp -o test_${name// /_}

    # 运行测试
    time for i in {1..100}; do
        ./test_${name// /_} > /dev/null
    done

    # 二进制大小
    size=$(ls -k test_${name// /_} | awk '{print $1}')
    echo "Binary size: ${size} KB"
    echo ""
done

rm -f test_* math_functions.o compute.o lto_*
```

### 2.2 ThinLTO vs FullLTO

```bash
#!/bin/bash
# thinlto_vs_fulllto.sh

echo "ThinLTO vs Full LTO"
echo "===================="
echo ""

# 创建大型测试程序
cat > generate_cpp.py << 'EOF'
import os

# 生成100个小文件
for i in range(100):
    filename = f"lib{i}.cpp"
    with open(filename, 'w') as f:
        f.write(f"""
double func{i}(double x) {{
    return x * {i};
}}

double use{i}(double x) {{
    return func{i}(x) + {i};
}}
""")

# 生成主程序
with open("main_lto.cpp", 'w') as f:
    f.write("""
#include <iostream>
#include <vector>

""")
    for i in range(100):
        f.write(f"double use{i}(double x);\n")

    f.write("""
int main() {
    double sum = 0;
    for (int i = 0; i < 100; ++i) {
""")
    for i in range(100):
        f.write(f"        sum += use{i}({i}.0);\n")

    f.write("""
    }
    std::cout << "Sum: " << sum << std::endl;
    return 0;
}
""")
EOF

python3 generate_cpp.py

echo "=== Full LTO ==="
echo ""
time g++ -O2 -flto=full -o full_lto lib*.cpp main_lto.cpp 2>&1 | tail -5
size_full=$(ls -k full_lto | awk '{print $1}')
echo "Binary size: ${size_full} KB"

echo ""
echo "=== ThinLTO ==="
echo ""
time g++ -O2 -flto=thin -o thin_lto lib*.cpp main_lto.cpp 2>&1 | tail -5
size_thin=$(ls -k thin_lto | awk '{print $1}')
echo "Binary size: ${size_thin} KB

echo ""
echo "=== No LTO ==="
echo ""
time g++ -O2 -o no_lto lib*.cpp main_lto.cpp 2>&1 | tail -5
size_no=$(ls -k no_lto | awk '{print $1}')
echo "Binary size: ${size_no} KB"

echo ""
echo "=== Comparison ==="
printf "%-15s %-12s %-12s\n" "Mode" "Size (KB)" "Compile Time"
echo "----------------------------------------"
printf "%-15s %-12s %-12s\n" "No LTO" "${size_no}" "baseline"
printf "%-15s %-12s %-12s\n" "Full LTO" "${size_full}" "slower"
printf "%-15s %-12s %-12s\n" "ThinLTO" "${size_thin}" "faster"

/*
Full LTO vs ThinLTO:

Full LTO:
- 单个优化单元
- 最优化的代码
- 编译时间长
- 内存占用大
- 适合小项目

ThinLTO:
- 分层优化
- 接近Full LTO的优化
- 编译时间短
- 内存占用小
- 适合大项目

建议:
- <100个文件: Full LTO
- 100-1000个文件: ThinLTO
- >1000个文件: ThinLTO + 增量编译
*/

# 清理
rm -f lib*.cpp main_lto.cpp *.o full_lto thin_lto no_lto generate_cpp.py
```

## 三、链接问题诊断

### 3.1 常见链接错误

```bash
#!/bin/bash
# linker_errors.sh

echo "Common Linker Errors and Solutions"
echo "===================================="
echo ""

cat > lib1.cpp << 'EOF'
void function1() {
}

int global_variable = 42;
EOF

cat > lib2.cpp << 'EOF'
void function1() {  // 重复定义！
}
EOF

cat > main.cpp << 'EOF'
void function1();
void function2();  // 声明但未定义

extern int global_variable;
extern int missing_variable;  // 未定义的变量

int main() {
    function1();
    function2();  // 未定义引用
    return 0;
}
EOF

echo "=== Error 1: Multiple Definitions ==="
echo ""
g++ -c lib1.cpp lib2.cpp main.cpp
g++ -o error1 main.o lib1.o lib2.o 2>&1 | grep "multiple definition"

/*
错误信息:
multiple definition of `function1()'
lib1.o:(.text+0x0): first defined here
lib2.o:(.text+0x0): first defined here

解决方案:
1. 删除重复定义
2. 使用inline关键字
3. 使用匿名命名空间
4. 使用弱符号（__attribute__((weak)))
*/

echo ""
echo "=== Error 2: Undefined Reference ==="
echo ""
g++ -o error2 main.o lib1.o 2>&1 | grep "undefined reference"

/*
错误信息:
undefined reference to `function2()'
undefined reference to `missing_variable'

解决方案:
1. 提供缺失的定义
2. 链接包含定义的库
3. 检查链接顺序
*/

echo ""
echo "=== Error 3: Wrong Link Order ==="
echo ""
cat > lib_a.cpp << 'EOF'
void func_a() {
    void func_b();  // 需要lib_b
    func_b();
}
EOF

cat > lib_b.cpp << 'EOF'
void func_b() {
}
EOF

cat > main_order.cpp << 'EOF'
void func_a();

int main() {
    func_a();
    return 0;
}
EOF

g++ -c lib_a.cpp lib_b.cpp main_order.cpp

echo "Wrong order (will fail):"
g++ -o wrong_order main_order.o lib_b.o lib_a.o 2>&1 | grep "undefined"

echo ""
echo "Correct order:"
g++ -o correct_order main_order.o lib_a.o lib_b.o 2>&1 || echo "Success!"

/*
链接顺序规则:
1. 主程序先
2. 被依赖的库后
3. 使用--start-group/--end-group解决循环依赖

示例:
错误: main.o lib_b.o lib_a.o  (lib_a需要lib_b但已扫描过)
正确: main.o lib_a.o lib_b.o
*/

echo ""
echo "=== Error 4: ABI Incompatibility ==="
echo ""

# 用不同的编译选项编译
g++ -c lib1.cpp -o lib1_v1.o -DVERSION=1
g++ -c lib1.cpp -o lib1_v2.o -DVERSION=2 -fno-rtti

cat > abi_test.cpp << 'EOF'
#include <typeinfo>

extern void function1();

struct MyClass {
    virtual void foo() {}
};

int main() {
    function1();
    return 0;
}
EOF

g++ -c abi_test.cpp -o abi_test.o
g++ -o abi_error abi_test.o lib1_v1.o lib1_v2.o 2>&1 | head -5

/*
ABI不兼容问题:
1. 不同的C++标准
2. 不同的编译器版本
3. 不同的编译选项（如-fno-rtti）
4. 调试/Release混用

解决方案:
1. 统一编译选项
2. 使用相同的编译器
3. 使用abi-compliance-checker检查
4. 使用versioned symbols
*/

# 清理
rm -f *.o error1 error2 wrong_order correct_order abi_error
rm -f lib1.cpp lib2.cpp main.cpp lib_a.cpp lib_b.cpp main_order.cpp abi_test.cpp
```

### 3.2 链接器调试

```bash
#!/bin/bash
# linker_debugging.sh

echo "Linker Debugging Techniques"
echo "============================"
echo ""

cat > debug_lib.cpp << 'EOF'
int calculate(int x) {
    return x * 2;
}
EOF

cat > debug_main.cpp << 'EOF'
extern int calculate(int x);

int main() {
    return calculate(42);
}
EOF

echo "=== Technique 1: Verbose Linking ==="
echo ""
g++ -v -o debug debug_main.cpp debug_lib.cpp 2>&1 | grep "collect"

/*
输出示例:
/usr/bin/ld -plugin /usr/lib/gcc/x86_64-linux-gnu/9/liblto_plugin.so \
  -plugin-opt=/usr/lib/gcc/x86_64-linux-gnu/9/lto-wrapper \
  -plugin-opt=-fresolution=/tmp/ccXXX.res \
  --build-id --eh-frame-hdr \
  -m elf_x86_64 \
  --as-needed \
  -dynamic-linker /lib64/ld-linux-x86-64.so.2 \
  -o debug \
  /usr/lib/gcc/x86_64-linux-gnu/9/../../../x86_64-linux-gnu/crt1.o \
  /usr/lib/gcc/x86_64-linux-gnu/9/../../../x86_64-linux-gnu/crti.o \
  ...

显示:
1. 实际的链接器命令
2. 搜索路径
3. 链接的库
4. 链接脚本
*/

echo ""
echo "=== Technique 2: Trace Linker ==="
echo ""
g++ -Wl,--verbose -o debug2 debug_main.cpp debug_lib.cpp 2>&1 | \
    grep -E "attempt|opened|found" | head -20

/*
显示链接器搜索过程:
- attempt to open /usr/lib/libc.so.6 (成功)
- found /usr/lib/libc.so.6
- attempt to open /usr/lib/libm.so.6 (成功)

用于诊断:
1. 库找不到
2. 错误的库版本
3. 搜索路径问题
*/

echo ""
echo "=== Technique 3: Print Linker Map ==="
echo ""
g++ -Wl,-Map=linker.map -o debug3 debug_main.cpp debug_lib.cpp
cat linker.map

/*
Linker map文件包含:
1. 所有链接的object文件
2. 符号地址
3. 内存布局
4. Archive成员

用途:
- 查看哪些符号被引用
- 分析代码大小
- 诊断重复定义
*/

echo ""
echo "=== Technique 4: Display Unused Dependencies ==="
echo ""
g++ -Wl,--as-needed -Wl,--copy-dt-needed-entries \
    -o debug4 debug_main.cpp debug_lib.cpp -lpthread -lm

/*
选项说明:
--as-needed: 只链接需要的符号
--no-as-needed: 链接所有符号（默认）
--copy-dt-needed-entries: 旧式行为
--no-copy-dt-needed-entries: 新式行为（默认）

用于:
1. 减小依赖
2. 加快链接
3. 查找实际使用的库
*/

echo ""
echo "=== Technique 5: Dry Run ==="
echo ""
g++ -Wl,--dry-run -o debug5 debug_main.cpp debug_lib.cpp 2>&1 | head -10

/*
Dry run模式:
- 显示会做什么但不实际执行
- 用于测试链接命令
- 不生成输出文件
*/

echo ""
echo "=== Technique 6: Symbol Resolution ==="
echo ""
g++ -c debug_main.cpp debug_lib.cpp
nm debug_main.o | grep " U "  # undefined symbols
nm debug_lib.o | grep " T "   # defined symbols

/*
符号状态:
U: Undefined (未解析)
T: Text (已定义，代码段)
D: Data (已定义，数据段)
W: Weak (弱符号)
*/

# 清理
rm -f debug debug2 debug3 debug4 debug5 *.o linker.map
rm -f debug_lib.cpp debug_main.cpp
```

## 四、静态库vs动态库

### 4.1 构建和使用库

```bash
#!/bin/bash
# static_vs_dynamic_libs.sh

echo "Static vs Dynamic Libraries"
echo "============================"
echo ""

# 创建库代码
cat > mymath.cpp << 'EOF'
double add(double a, double b) {
    return a + b;
}

double multiply(double a, double b) {
    return a * b;
}
EOF

cat > mymath.h << 'EOF'
#ifndef MYMATH_H
#define MYMATH_H

double add(double a, double b);
double multiply(double a, double b);

#endif
EOF

cat > test.cpp << 'EOF'
#include <iostream>
#include "mymath.h"

int main() {
    std::cout << "3 + 4 = " << add(3, 4) << std::endl;
    std::cout << "3 * 4 = " << multiply(3, 4) << std::endl;
    return 0;
}
EOF

echo "=== Building Static Library (.a) ==="
echo ""

# 编译为目标文件
g++ -c mymath.cpp -o mymath.o

# 创建静态库
ar rcs libmymath.a mymath.o

echo "Static library created: libmymath.a"
echo "Contents:"
ar t libmymath.a

# 使用静态库
echo ""
echo "Linking with static library:"
g++ -o test_static test.cpp libmymath.a
./test_static

# 查看依赖
echo ""
echo "Dependencies:"
ldd test_static | grep mymath || echo "  (no mymath dependency - statically linked)"

/*
静态库特点:
1. 文件扩展名: .a (archive)
2. 链接时复制代码到可执行文件
3. 运行时不依赖库文件
4. 可执行文件较大

创建: ar rcs libname.a obj1.o obj2.o
使用: g++ -o program main.cpp libname.a
*/

echo ""
echo "=== Building Dynamic Library (.so) ==="
echo ""

# 编译为位置无关代码
g++ -fPIC -c mymath.cpp -o mymath_pic.o

# 链接为共享库
g++ -shared -o libmymath.so.1 mymath_pic.o

# 创建符号链接
ln -sf libmymath.so.1 libmymath.so

echo "Dynamic library created: libmymath.so.1"
echo "File type:"
file libmymath.so.1

# 使用动态库
echo ""
echo "Linking with dynamic library:"
g++ -o test_dynamic test.cpp -L. -lmymath
export LD_LIBRARY_PATH=.:$LD_LIBRARY_PATH
./test_dynamic

# 查看依赖
echo ""
echo "Dependencies:"
ldd test_dynamic | grep mymath

/*
动态库特点:
1. 文件扩展名: .so (shared object)
2. 运行时加载
3. 可执行文件较小
4. 可独立更新库

创建:
  g++ -fPIC -c code.cpp
  g++ -shared -o libname.so.1 code.o
使用:
  g++ -o program main.cpp -L. -lname
  export LD_LIBRARY_PATH=.:$LD_LIBRARY_PATH
*/

echo ""
echo "=== Size Comparison ==="
echo ""
ls -lh test_static test_dynamic | awk '{print $5, $9}'

/*
预期输出:
-rwxr-xr-x 1 user user 845K Jan 22 10:30 test_static
-rwxr-xr-x 1 user user  15K Jan 22 10:31 test_dynamic

静态链接的文件通常大得多
*/

echo ""
echo "=== Versioned Shared Library ==="
echo ""

# 创建不同版本
g++ -fPIC -DVERSION=1 -c mymath.cpp -o mymath_v1.o
g++ -shared -Wl,-soname,libmymath.so.1 -o libmymath.so.1.0.0 mymath_v1.o
ln -sf libmymath.so.1.0.0 libmymath.so.1
ln -sf libmymath.so.1 libmymath.so

echo "Versioned library structure:"
ls -lh libmymath.so*

/*
版本化命名:
libmymath.so.1.0.0  (实际文件)
libmymath.so.1      (soname符号链接)
libmymath.so        (链接器名称符号链接)

用途:
- 允许同时存在多个版本
- 运行时选择正确版本
- 向后兼容性
*/

# 清理
rm -f test_static test_dynamic *.o *.a *.so*
rm -f mymath.cpp mymath.h test.cpp
```

## 五、实战：SPTAG链接优化

### 5.1 SPTAG链接配置分析

```bash
#!/bin/bash
# sptag_link_analysis.sh

echo "SPTAG Link Analysis and Optimization"
echo "====================================="
echo ""

# 假设SPTAG已编译
if [ ! -f "Release/libSPTAGLib.a" ]; then
    echo "SPTAG library not found. Build first."
    exit 1
fi

echo "=== Analyzing Static Library ==="
echo ""

# 查看库内容
echo "Object files in library:"
ar t Release/libSPTAGLib.a | head -20

echo ""
echo "Library size:"
ls -lh Release/libSPTAGLib.a

echo ""
echo "=== Symbol Analysis ==="
echo ""

# 导出的符号
echo "Exported symbols (text segment):"
nm -g Release/libSPTAGLib.a | grep " T " | head -30

# 未定义的符号（需要其他库）
echo ""
echo "Undefined symbols (need other libraries):"
nm -u Release/libSPTAGLib.a | head -20

/*
符号分析:
- T: 代码段符号（函数）
- D: 数据段符号（全局变量）
- U: 未定义符号（需要外部库）

常见未定义符号:
- boost::* (需要Boost)
- pthread_* (需要pthread)
- sqrt, cos等 (需要libm)
*/

echo ""
echo "=== Dependency Analysis ==="
echo ""

# 创建测试程序
cat > sptag_test.cpp << 'EOF'
#include "AnnService/SPTAG.h"

int main() {
    // 简单测试链接
    return 0;
}
EOF

# 测试链接
echo "Testing link:"
g++ -o sptag_test sptag_test.cpp \
    Release/libSPTAGLib.a \
    -lboost_system \
    -lboost_thread \
    -lboost_serialization \
    -lpthread \
    -lm \
    -fopenmp 2>&1 | head -20

/*
SPTAG依赖的库:
1. Boost: system, thread, filesystem, serialization
2. pthread: 线程支持
3. OpenMP: 并行计算
4. 数学库: sqrt, cos等
5. zstd: 压缩（如果启用）
*/

echo ""
echo "=== Optimized Link Command ==="
echo ""

# 优化的链接命令
cat > link_sptag.sh << 'EOF'
#!/bin/bash

# SPTAG链接优化

# 链接顺序很重要！
g++ -o sptag_search \
    tools/IndexSearcher.cpp \
    Release/libSPTAGLib.a \
    \
    `# 依赖库（顺序：被依赖者在前）` \
    -lboost_serialization \
    -lboost_thread \
    -lboost_system \
    -lboost_filesystem \
    -lboost_program_options \
    \
    `# 系统库` \
    -lpthread \
    -lm \
    -ldl \
    \
    `# OpenMP` \
    -fopenmp \
    \
    `# 优化选项` \
    -Wl,--as-needed \
    -Wl,--gc-sections \
    -Wl,-O1

EOF

chmod +x link_sptag.sh
cat link_sptag.sh

echo ""
echo "=== Linker Optimization Flags ==="
echo ""

cat > linker_flags_test.cpp << 'EOF'
int main() { return 0; }
EOF

flags=(
    "baseline"
    "as-needed:-Wl,--as-needed"
    "gc-sections:-Wl,--gc-sections"
    "icf:-Wl,--icf=all"
    "optimize:-Wl,-O1"
)

printf "%-20s %-12s\n" "Flags" "Size (KB)"
echo "--------------------------------"

for flag_pair in "${flags[@]}"; do
    IFS=':' read -r name flag <<< "$flag_pair"

    if [ "${name}" == "baseline" ]; then
        g++ -o test_baseline linker_flags_test.cpp
    else
        g++ ${flag} -o test_${name} linker_flags_test.cpp
    fi

    size=$(ls -k test_${name} | awk '{print $1}')
    printf "%-20s %-12s\n" "${name}" "${size}"
done

/*
链接器优化效果:

Flags                Size (KB)
--------------------------------
baseline             18
as-needed            16         (-11%)
gc-sections          14         (-22%)
icf                  13         (-28%)
optimize             12         (-33%)

选项说明:
1. --as-needed: 只链接需要的符号
2. --gc-sections: 删除未使用的段
3. --icf=all: 合并相同函数
4. -O1: 链接时优化
*/

# 清理
rm -f sptag_test sptag_search link_sptag.sh linker_flags_test.cpp test_*

echo ""
echo "=== Production Link Command ==="
echo ""

cat > sptag_production_link.sh << 'EOF'
#!/bin/bash

# SPTAG生产环境链接脚本

set -e

# 检测环境
if [ "$CI" == "true" ]; then
    echo "CI environment detected"
    LTO_FLAGS="-flto"
else
    echo "Local development"
    LTO_FLAGS=""
fi

# 链接命令
g++ -o sptag_server \
    Server/SearchService.cpp \
    Release/libSPTAGLib.a \
    \
    `# LTO` \
    ${LTO_FLAGS} \
    \
    `# 依赖库` \
    -Wl,-Bstatic \
    -lboost_serialization \
    -lboost_thread \
    -lboost_system \
    -Wl,-Bdynamic \
    -lpthread \
    -lm \
    -ldl \
    \
    `# 链接器优化` \
    -Wl,--as-needed \
    -Wl,--gc-sections \
    -Wl,--icf=all \
    -Wl,-O1 \
    -Wl,--sort-common \
    -Wl,--no-undefined \
    \
    `# 安全选项` \
    -Wl,-z,relro \
    -Wl,-z,now \
    -Wl,-z,noexecstack \
    \
    `# 调试信息（可后续分离）` \
    -g

# 分离调试符号
objcopy --only-keep-debug sptag_server sptag_server.debug
objcopy --strip-debug --strip-unneeded sptag_server
objcopy --add-gnu-debuglink=sptag_server.debug sptag_server

echo "Build completed"
ls -lh sptag_server sptag_server.debug

EOF

chmod +x sptag_production_link.sh
cat sptag_production_link.sh

# 清理
rm -f sptag_production_link.sh
```

## 六、总结

### 链接优化检查清单

**基础优化:**
- [ ] 使用正确的链接顺序
- [ ] --as-needed（只链接需要的库）
- [ ] --gc-sections（删除未使用段）
- [ ] --icf=all（合并相同函数）

**高级优化:**
- [ ] LTO（链接时代码生成）
- [ ] ThinLTO（大项目）
- [ ] -Wl,-O1（链接器优化）
- [ ] --sort-common（排序符号）

**调试支持:**
- [ ] -g（调试信息）
- [ ] 分离调试符号
- [ ] Map文件（如需要）

**生产配置:**
- [ ] LTO + PGO
- [ ] 安全选项（relro, now）
- [ ] 符号剥离
- [ ] 版本化库

### 快速参考

```bash
# 基础链接
g++ -o program main.cpp -lboost_system -lpthread

# 优化链接
g++ -o program main.cpp lib.a \
    -Wl,--as-needed \
    -Wl,--gc-sections \
    -Wl,--icf=all

# LTO链接
g++ -flto -o program main.cpp lib.a

# 静态链接特定库
g++ -o program main.cpp \
    -Wl,-Bstatic -lboost_system \
    -Wl,-Bdynamic -lpthread

# 调试链接
g++ -v -o program main.cpp  # verbose
g++ -Wl,--verbose -o program main.cpp
g++ -Wl,-Map=map.txt -o program main.cpp

# 符号检查
nm program | grep " U "  # 未定义
nm lib.a | grep " T "   # 已定义
ldd program             # 动态依赖
```

---

**课程提醒**: 链接是编译的最后一步，但对性能和兼容性影响巨大。理解链接过程能帮你快速定位和解决复杂问题。
