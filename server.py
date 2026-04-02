#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
语音合成工具本地服务器
启动方式: python3 server.py
访问地址: http://localhost:8080
"""

import os
import json
import re
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import parse_qs, urlparse
from datetime import datetime

RESULT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'result')

# 确保result目录存在
os.makedirs(RESULT_DIR, exist_ok=True)


class TTSHandler(SimpleHTTPRequestHandler):
    """自定义请求处理器"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.dirname(os.path.abspath(__file__)), **kwargs)

    def do_OPTIONS(self):
        """处理CORS预检请求"""
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        """处理GET请求"""
        parsed = urlparse(self.path)

        if parsed.path == '/api/files':
            # 获取文件列表
            self.handle_get_files()
        elif parsed.path == '/api/audio':
            # 获取音频文件
            params = parse_qs(parsed.query)
            filename = params.get('file', [None])[0]
            if filename:
                self.handle_get_audio(filename)
            else:
                self.send_error(400, 'Missing filename')
        else:
            # 其他请求按默认方式处理
            super().do_GET()

    def do_POST(self):
        """处理POST请求"""
        parsed = urlparse(self.path)

        if parsed.path == '/api/save':
            # 保存音频文件
            self.handle_save_audio()
        elif parsed.path == '/api/delete':
            # 删除文件
            self.handle_delete_audio()
        else:
            self.send_error(404, 'Not Found')

    def handle_get_files(self):
        """获取音频文件列表"""
        try:
            files = []
            for filename in os.listdir(RESULT_DIR):
                filepath = os.path.join(RESULT_DIR, filename)
                if os.path.isfile(filepath) and filename.endswith(('.mp3', '.wav', '.flac')):
                    stat = os.stat(filepath)
                    files.append({
                        'name': filename,
                        'size': stat.st_size,
                        'time': stat.st_mtime
                    })

            # 按时间倒序排列
            files.sort(key=lambda x: x['time'], reverse=True)

            self.send_json_response({'success': True, 'files': files})
        except Exception as e:
            self.send_json_response({'success': False, 'error': str(e)}, 500)

    def handle_save_audio(self):
        """保存音频文件"""
        try:
            content_length = int(self.headers.get('Content-Length', 0))
            content_type = self.headers.get('Content-Type', '')

            if 'application/json' in content_type:
                # JSON格式：包含文件名和hex数据
                body = self.rfile.read(content_length)
                data = json.loads(body)

                filename = data.get('filename')
                hex_data = data.get('data')
                format_type = data.get('format', 'mp3')

                if not filename or not hex_data:
                    self.send_json_response({'success': False, 'error': '缺少参数'}, 400)
                    return

                # 检查文件名是否包含非法字符
                filename = re.sub(r'[^\w\u4e00-\u9fa5\-]', '', filename)
                filename = f"{filename}.{format_type}"

                filepath = os.path.join(RESULT_DIR, filename)

                # hex转bytes
                audio_bytes = bytes.fromhex(hex_data)

                with open(filepath, 'wb') as f:
                    f.write(audio_bytes)

                self.send_json_response({
                    'success': True,
                    'filename': filename,
                    'size': len(audio_bytes)
                })
            else:
                self.send_json_response({'success': False, 'error': '不支持的格式'}, 400)

        except Exception as e:
            self.send_json_response({'success': False, 'error': str(e)}, 500)

    def handle_get_audio(self, filename):
        """获取音频文件"""
        try:
            # 安全检查
            filename = os.path.basename(filename)
            if '..' in filename or '/' in filename or '\\' in filename:
                self.send_error(400, 'Invalid filename')
                return

            filepath = os.path.join(RESULT_DIR, filename)
            if not os.path.exists(filepath):
                self.send_error(404, 'File not found')
                return

            # 确定MIME类型
            ext = filename.split('.')[-1].lower()
            mime_types = {
                'mp3': 'audio/mpeg',
                'wav': 'audio/wav',
                'flac': 'audio/flac'
            }
            mime_type = mime_types.get(ext, 'application/octet-stream')

            with open(filepath, 'rb') as f:
                data = f.read()

            self.send_response(200)
            self.send_header('Content-Type', mime_type)
            self.send_header('Content-Length', len(data))
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(data)

        except Exception as e:
            self.send_error(500, str(e))

    def handle_delete_audio(self):
        """删除音频文件"""
        try:
            content_length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(content_length)
            data = json.loads(body)

            filename = data.get('filename')
            if not filename:
                self.send_json_response({'success': False, 'error': '缺少文件名'}, 400)
                return

            # 安全检查
            filename = os.path.basename(filename)
            if '..' in filename or '/' in filename or '\\' in filename:
                self.send_json_response({'success': False, 'error': '非法文件名'}, 400)
                return

            filepath = os.path.join(RESULT_DIR, filename)
            if os.path.exists(filepath):
                os.remove(filepath)
                self.send_json_response({'success': True})
            else:
                self.send_json_response({'success': False, 'error': '文件不存在'}, 404)

        except Exception as e:
            self.send_json_response({'success': False, 'error': str(e)}, 500)

    def send_json_response(self, data, status=200):
        """发送JSON响应"""
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def log_message(self, format, *args):
        """简化日志输出"""
        print(f"[{self.log_date_time_string()}] {args[0]}")


def main():
    """启动服务器"""
    port = 8080
    server = HTTPServer(('localhost', port), TTSHandler)

    print(f"\n{'='*50}")
    print(f"  语音合成工具服务器")
    print(f"{'='*50}")
    print(f"  访问地址: http://localhost:{port}")
    print(f"  音频目录: {RESULT_DIR}")
    print(f"{'='*50}")
    print(f"  按 Ctrl+C 停止服务器\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务器已停止")
        server.shutdown()


if __name__ == '__main__':
    main()
