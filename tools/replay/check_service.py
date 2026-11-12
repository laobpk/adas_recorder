"""Read-only local service diagnosis; never starts or kills a process."""
import argparse
import json
import socket
from urllib.request import urlopen
from urllib.error import HTTPError, URLError


def check(port=8765):
    base=f'http://127.0.0.1:{port}'
    try:
        with socket.create_connection(('127.0.0.1',port),timeout=2):pass
    except ConnectionRefusedError:
        return dict(status='not_listening',message='端口没有监听：回放服务尚未启动或已经退出。')
    except OSError as e:
        return dict(status='connection_failed',message='无法连接本机端口：'+str(e))
    try:
        with urlopen(base+'/api/health',timeout=3) as response:health=json.load(response)
        if health.get('service')!='adas-replay' or health.get('healthSchema')!=1:
            return dict(status='unexpected_service',message='端口有响应，但不是已识别的ADAS回放服务；不要直接结束占用进程。')
        if not health.get('dataRootAvailable'):
            return dict(status='data_root_missing',message='服务在运行，但数据根目录不可用。')
        with urlopen(base+'/api/sessions',timeout=3) as response:sessions=json.load(response)
        if not isinstance(sessions,list):raise ValueError('Invalid sessions response')
        return dict(status='ready',message='服务与会话列表可用。',sessions=len(sessions),url=base)
    except HTTPError as e:
        return dict(status='http_error',httpStatus=e.code,message='端口已响应但接口异常：可能是旧服务、其他程序或访问限制。')
    except (URLError,TimeoutError,ValueError,AttributeError,OSError) as e:
        return dict(status='response_failed',message='端口存在，但服务未返回有效结果：'+str(e))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--port',type=int,default=8765);args=parser.parse_args()
    result=check(args.port);print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(0 if result['status']=='ready' else 1)
