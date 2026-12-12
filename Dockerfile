# 쇼핑몰 프로그램을 인터넷 서버에서 돌리기 (v118) — Render 등에서 이 파일로 자동 설치돼요.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONUTF8=1 PYTHONIOENCODING=utf-8 \
    SHOP_SERVER=1 SHOP2_NO_RESTART=1 \
    SHOP2_DB=/data/shop2.sqlite3 SHOP2_MEDIA=/data/media SHOP2_UPLOAD_LOG=/data/shop2_upload_log.json \
    SHOP2_AGENT_CHATS=/data/agent_chats.json SHOP2_DESIGN_DIR=/data/design_projects \
    SHOP_KEY_VAULT=/data/secure_keys.json SHOP2_MOBILE_FLAG=/data/mobile_on \
    SHOP2_CHROME=/usr/bin/chromium SHOP2_FONT=/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf

# 상세페이지 검수용 크롬 · 한글 글꼴 (영상 도구는 pip 의 imageio-ffmpeg 에 들어 있어요)
RUN apt-get update && apt-get install -y --no-install-recommends chromium fonts-nanum ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements_server.txt .
RUN pip install --no-cache-dir -r requirements_server.txt
COPY . .

EXPOSE 8600
# /data = 서버를 다시 켜도 남는 저장 공간 (상품·설정·사진·영상·키)
CMD ["sh", "-c", "mkdir -p /data/media && exec python -m uvicorn shop2.web:app --host 0.0.0.0 --port ${PORT:-8600} --proxy-headers --forwarded-allow-ips='*'"]
