import requests
import json
import re

from log.log import Log

update = Log("update")
RELEASE_API_URL = "https://api.github.com/repos/LangQi99/Fast_Cidaren/releases/latest"


def _version_key(version):
    return tuple(int(part) for part in re.findall(r'\d+', str(version)))


def is_newer_version(candidate, current):
    candidate_key = _version_key(candidate)
    return bool(candidate_key) and candidate_key > _version_key(current)


def get_update() -> str:
    try:
        response = requests.get(RELEASE_API_URL)
        if response.status_code == 200:
            data = json.loads(response.text)
            return re.sub(r'^v', '', data["tag_name"], flags=re.IGNORECASE)
        else:
            update.logger.error("获取更新失败")
            return '0'
    except:
        update.logger.error("获取更新失败")
        return '0'


def get_update_detail() -> str:
    try:
        response = requests.get(RELEASE_API_URL)
        if response.status_code == 200:
            data = json.loads(response.text)
            return data["body"]
        else:
            update.logger.error("获取更新内容失败")
            return 'null'
    except:
        update.logger.error("获取更新内容失败")
        return 'null'
