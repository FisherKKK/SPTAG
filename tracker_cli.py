#!/usr/bin/env python3
# SPTAG Learning Progress Tracker
# 学习进度追踪工具

import os
import json
import datetime
from pathlib import Path

class LearningTracker:
    def __init__(self, data_file="learning_progress.json"):
        self.data_file = Path(data_file)
        self.progress = self.load_progress()

    def load_progress(self):
        """加载学习进度"""
        if self.data_file.exists():
            with open(self.data_file, 'r') as f:
                return json.load(f)
        return {
            "student_name": "",
            "start_date": "",
            "completed_courses": [],
            "current_phase": "基础入门",
            "total_hours": 0,
            "skills_earned": [],
            "projects_completed": []
        }

    def save_progress(self):
        """保存学习进度"""
        with open(self.data_file, 'w') as f:
            json.dump(self.progress, f, indent=2)

    def update_student_info(self, name, email=""):
        """更新学生信息"""
        self.progress["student_name"] = name
        self.progress["email"] = email
        self.progress["start_date"] = datetime.datetime.now().isoformat()
        self.save_progress()

    def mark_course_complete(self, course_file):
        """标记课程完成"""
        if course_file not in self.progress["completed_courses"]:
            self.progress["completed_courses"].append(course_file)
            self.save_progress()
            return True
        return False

    def update_hours(self, hours):
        """更新学习时长"""
        self.progress["total_hours"] += hours
        self.save_progress()

    def add_skill(self, skill):
        """添加获得技能"""
        if skill not in self.progress["skills_earned"]:
            self.progress["skills_earned"].append(skill)
            self.save_progress()

    def complete_project(self, project_name):
        """完成项目"""
        if project_name not in self.progress["projects_completed"]:
            self.progress["projects_completed"].append({
                "name": project_name,
                "date": datetime.datetime.now().isoformat()
            })
            self.save_progress()

    def generate_report(self):
        """生成学习报告"""
        print("=" * 60)
        print("SPTAG学习进度报告")
        print("=" * 60)
        print()
        print(f"学生: {self.progress['student_name']}")
        print(f"开始时间: {self.progress['start_date']}")
        print(f"学习时长: {self.progress['total_hours']} 小时")
        print()

        print(f"已完成课程: {len(self.progress['completed_courses'])}/63")
        print()

        print("技能掌握:")
        for skill in self.progress["skills_earned"]:
            print(f"  ✓ {skill}")
        print()

        print("已完成项目:")
        for proj in self.progress["projects_completed"]:
            print(f"  - {proj['name']} ({proj['date']})")
        print()

        # 计算完成度
        total_courses = 63
        completed = len(self.progress["completed_courses"])
        percentage = (completed / total_courses) * 100
        print(f"课程完成度: {completed}/{total_courses} ({percentage:.1f}%)")
        print("=" * 60)


class CourseCatalog:
    """课程目录"""

    COURSES = {
        # 基础系列
        "Day01": {"file": "course_Day01_SPANN架构基础.md", "topic": "SPANN架构", "days": 1},
        "Day02": {"file": "course_Day02_数据组织与存储.md", "topic": "数据组织", "days": 1},
        "Day03": {"file": "course_Day03_异步IO基础.md", "topic": "异步IO", "days": 1},
        "Day04": {"file": "course_Day04_Windows_IOCP与跨平台设计.md", "topic": "IOCP", "days": 1},
        "Day05": {"file": "course_Day05_批量IO与并发控制.md", "topic": "批量IO", "days": 1},
        "Day06": {"file": "course_Day06_SPDK入门.md", "topic": "SPDK", "days": 1},
        "Day07": {"file": "course_Day07_SPDK内存管理.md", "topic": "SPDK内存", "days": 1},
        "Day08": {"file": "course_Day08_压缩与量化技术.md", "topic": "压缩量化", "days": 1},
        "Day09": {"file": "course_Day09_缓存系统设计.md", "topic": "缓存", "days": 1},
        "Day10": {"file": "course_Day10_SPFresh在线更新.md", "topic": "SPFresh", "days": 1},
        "Day11": {"file": "course_Day11_性能分析与调优.md", "topic": "性能分析", "days": 1},
        "Day12": {"file": "course_Day12_数据布局优化.md", "topic": "数据布局", "days": 1},
        "Day13": {"file": "course_Day13_高级IO优化.md", "topic": "高级IO", "days": 1},
        "Day14": {"file": "course_Day14_系统设计实战.md", "topic": "系统设计", "days": 1},

        # 编译构建
        "CMake基础": {"file": "course_CMakeOptimization_实战.md", "topic": "CMake", "type": "实战"},
        "CMake高级": {"file": "course_CMakeAdvanced_实战.md", "topic": "CMake高级", "type": "实战"},
        "GCC优化": {"file": "course_GCCOptimization_实战.md", "topic": "GCC优化", "type": "实战"},
        "编译标志": {"file": "course_CompilerFlags_实战.md", "topic": "编译标志", "type": "实战"},
        "构建优化": {"file": "course_BuildOptimization_实战.md", "topic": "构建优化", "type": "实战"},
        "生产构建": {"file": "course_ProductionBuild_最佳实践.md", "topic": "生产构建", "type": "实战"},
        "链接优化": {"file": "course_LinkerOptimization_实战.md", "topic": "链接优化", "type": "实战"},
        "性能工具": {"file": "course_PerformanceTools_实战.md", "topic": "性能工具", "type": "实战"},

        # 算法补充
        "图索引": {"file": "course_GraphIndexAlgorithm_补充.md", "topic": "图索引", "type": "补充"},
        "学习索引": {"file": "course_LearnedIndex_补充.md", "topic": "学习索引", "type": "补充"},
        "SIMD优化": {"file": "course_SimdOptimization_补充.md", "topic": "SIMD", "type": "补充"},
        "NUMA优化": {"file": "course_NumaOptimization_补充.md", "topic": "NUMA", "type": "补充"},
        "并发优化": {"file": "course_ConcurrencyOptimization_补充.md", "topic": "并发", "type": "补充"},
        "缓存优化": {"file": "course_CacheOptimization_补充.md", "topic": "缓存", "type": "补充"},

        # 生产实战
        "容量规划": {"file": "course_CapacityPlanning_实践.md", "topic": "容量规划", "type": "实践"},
        "混沌工程": {"file": "course_ChaosEngineering_实践.md", "topic": "混沌工程", "type": "实践"},
        "灾难恢复": {"file": "course_DisasterRecovery_实践.md", "topic": "灾难恢复", "type": "实践"},
        "监控告警": {"file": "course_MonitoringAlerting_实践.md", "topic": "监控告警", "type": "实践"},
        "生产调试": {"file": "course_ProductionDebugging_实践.md", "topic": "生产调试", "type": "实践"},
    }

    @classmethod
    def get_course_by_topic(cls, topic):
        """根据主题查找课程"""
        for course_id, info in cls.COURSES.items():
            if info["topic"] == topic:
                return info
        return None

    @classmethod
    def get_courses_by_type(cls, course_type):
        """根据类型获取课程列表"""
        if course_type not in ["实战", "补充", "实践"]:
            return []

        return [(id, info) for id, info in cls.COURSES.items()
                if info.get("type") == course_type]

    @classmethod
    def get_learning_path(cls, path_name):
        """获取学习路径"""
        paths = {
            "快速入门": ["Day01", "Day02", "Day03", "Day04", "Day05",
                      "Day06", "Day07", "Day08", "Day09", "Day10",
                      "Day11", "Day12", "Day13", "Day14"],

            "编译构建": ["CMake基础", "CMake高级", "GCC优化",
                        "编译标志", "构建优化"],

            "性能优化": ["SIMD优化", "NUMA优化", "并发优化",
                        "性能工具"],

            "生产部署": ["容量规划", "监控告警", "生产调试",
                        "混沌工程", "灾难恢复"],
        }

        return paths.get(path_name, [])

    @classmethod
    def calculate_completion(cls, completed_courses):
        """计算完成度"""
        total = len(cls.COURSES)
        return (len(completed_courses) / total) * 100


def main():
    tracker = LearningTracker()
    catalog = CourseCatalog()

    print("==========================================")
    print("SPTAG学习进度追踪系统")
    print("==========================================")
    print()

    # 学生信息
    print("请输入你的信息:"
    name = input("姓名: ")
    tracker.update_student_info(name)

    # 选择学习路径
    print("\n选择学习路径:")
    print("  1) 快速入门 (14天)")
    print("  2) 编译构建专家 (8周)")
    print("  3) 性能优化专家 (8周)")
    print("  4) 生产运维专家 (8周)")

    choice = input("\n选择 (1-4): ")

    paths = {
        "1": "快速入门",
        "2": "编译构建",
        "3": "性能优化",
        "4": "生产部署"
    }

    path_name = paths.get(choice, "快速入门")
    courses = catalog.get_learning_path(path_name)

    print(f"\n选择的学习路径: {path_name}")
    print("\n推荐课程:")

    for course_id in courses[:5]:  # 显示前5个
        info = catalog.COURSES[course_id]
        print(f"  {course_id}: {info['topic']} ({info.get('type', '基础')})")

    print(f"... 等 {len(courses)} 门课程")

    # 计划学习
    print("\n学习计划:")
    weeks = (len(courses) + 6) // 7  # 向上取整
    print(f"  建议学习周期: {weeks} 周")

    print("\n开始学习？")
    print("  ./tracker_cli.py start")

    # 保存学习计划
    tracker.progress["learning_path"] = path_name
    tracker.progress["planned_courses"] = courses
    tracker.save_progress()


class CLI:
    """命令行界面"""

    def __init__(self, tracker, catalog):
        self.tracker = tracker
        self.catalog = catalog

    def show_progress(self):
        """显示进度"""
        tracker.generate_report()

    def start_course(self, course_id):
        """开始课程"""
        course_info = self.catalog.COURSES.get(course_id)
        if not course_info:
            print(f"错误: 找不到课程 {course_id}")
            return

        print(f"开始课程: {course_id}")
        print(f"主题: {course_info['topic']}")
        print(f"文件: {course_info['file']}")

        input("\n按回车开始学习...")
        self.tracker.mark_course_complete(course_info["file"])

    def complete_course(self, course_file):
        """完成课程"""
        if self.tracker.mark_course_complete(course_file):
            print(f"✓ 已完成: {course_file}")
        else:
            print(f"课程已完成: {course_file}")

    def show_recommendations(self):
        """显示推荐课程"""
        completed = self.tracker.progress["completed_courses"]

        # 基于已完成课程推荐
        if any("CMake" in c for c in completed):
            print("\n推荐课程:")
            print("  - GCC优化")
            print("  - 链接优化")
            print("  - 性能工具")

        if any("性能" in c for c in completed):
            print("\n推荐课程:")
            print("  - SIMD优化")
            print("  - NUMA优化")
            print("  - 并发优化")

        if any("Day09" in c or "Day10" in c for c in completed):
            print("\n推荐课程:")
            print("  - 缓存优化")
            print("  - 系统架构")


def main_cli():
    """主CLI入口"""
    tracker = LearningTracker()
    catalog = CourseCatalog()
    cli = CLI(tracker, catalog)

    import sys

    if len(sys.argv) < 2:
        print("SPTAG学习进度追踪系统")
        print("用法:")
        "  show          - 显示学习进度")
        "  start <id>    - 开始课程"
        "  complete <file> - 完成课程"
        "  recommend     - 推荐课程"
        sys.exit(0)

    command = sys.argv[1]

    if command == "show":
        cli.show_progress()
    elif command == "start":
        if len(sys.argv) < 3:
            print("用法: ./tracker_cli.py start <course_id>")
            sys.exit(1)
        cli.start_course(sys.argv[2])
    elif command == "complete":
        if len(sys.argv) < 3:
            print("用法: ./tracker_cli.py complete <course_file>")
            sys.exit(1)
        cli.complete_course(sys.argv[2])
    elif command == "recommend":
        cli.show_recommendations()
    else:
        print("未知命令")
        sys.exit(1)


if __name__ == "__main__":
    main_cli()
