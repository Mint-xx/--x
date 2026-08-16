#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import time

# ---------- 检查依赖 ----------
try:
    import requests
except ImportError:
    print("❌ 缺少 requests 库，请先安装：")
    print("   pip install requests")
    print("或")
    print("   py -m pip install requests")
    input("\n按 Enter 键退出...")
    sys.exit(1)

import argparse
import os

def measure_latency(url, num_requests=5, timeout=5):
    latencies = []
    for i in range(num_requests):
        try:
            start = time.perf_counter()
            resp = requests.head(url, timeout=timeout)
            end = time.perf_counter()
            if resp.status_code in (200, 301, 302, 304):
                latencies.append((end - start) * 1000)
            else:
                print(f"  请求 {i+1}: HTTP {resp.status_code}，忽略")
        except requests.exceptions.RequestException as e:
            print(f"  请求 {i+1} 失败: {e}")
    if not latencies:
        return None
    return sum(latencies) / len(latencies)

def get_file_size(url, timeout=10):
    try:
        resp = requests.head(url, timeout=timeout)
        if resp.status_code != 200:
            return None
        content_length = resp.headers.get('Content-Length')
        if content_length is None:
            return None
        return int(content_length)
    except Exception:
        return None

def measure_download_speed(url, expected_size=None, timeout=30):
    if expected_size is None:
        expected_size = get_file_size(url)
    start_time = time.perf_counter()
    try:
        resp = requests.get(url, stream=True, timeout=timeout)
        resp.raise_for_status()
        downloaded = 0
        for chunk in resp.iter_content(chunk_size=1024*1024):
            if chunk:
                downloaded += len(chunk)
        end_time = time.perf_counter()
        total_time = end_time - start_time
        if expected_size is None:
            expected_size = downloaded
        if total_time <= 0:
            return 0, total_time
        speed_mb_s = expected_size / (1024 * 1024) / total_time
        return speed_mb_s, total_time
    except Exception as e:
        print(f"下载失败: {e}")
        return None, None

def main():
    parser = argparse.ArgumentParser(description="测试 Cloudflare Tunnel 的延迟和下载速度")
    parser.add_argument("base_url", nargs='?', help="Cloudflare Tunnel 公网地址")
    parser.add_argument("--path", "-p", default="/test.bin", help="测试文件路径，默认为 /test.bin")
    parser.add_argument("--requests", "-r", type=int, default=5, help="延迟测试请求次数（默认5）")
    parser.add_argument("--timeout", "-t", type=int, default=10, help="请求超时时间（秒）")
    args = parser.parse_args()

    if not args.base_url:
        args.base_url = input("请输入 Cloudflare Tunnel 地址（如 https://xxxx.trycloudflare.com）: ").strip()
        if not args.base_url:
            print("错误：未输入地址")
            input("按 Enter 键退出...")
            sys.exit(1)

    base_url = args.base_url.rstrip('/')
    test_url = base_url + args.path

    print("="*60)
    print(f"测试目标: {test_url}")
    print("="*60)

    print("\n📡 正在测量延迟 (HEAD请求)...")
    avg_latency = measure_latency(test_url, num_requests=args.requests, timeout=args.timeout)
    if avg_latency is not None:
        print(f"✅ 平均延迟: {avg_latency:.2f} ms (基于 {args.requests} 次请求)")
    else:
        print("❌ 延迟测量失败，请检查URL是否正确")

    print("\n📥 正在测量下载速度...")
    speed, duration = measure_download_speed(test_url, timeout=args.timeout)
    if speed is not None:
        print(f"✅ 下载速度: {speed:.2f} MB/s  ({speed*8:.2f} Mbps)")
        print(f"   耗时: {duration:.2f} 秒")
    else:
        print("❌ 下载速度测量失败，请确保测试文件存在（如 /test.bin）")

    print("\n" + "="*60)
    print("测试结束")
    input("按 Enter 键退出...")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n❌ 发生未捕获异常: {e}")
        import traceback
        traceback.print_exc()
        input("按 Enter 键退出...")