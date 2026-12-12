#!/bin/bash
# 자동 실행을 끕니다 (프로그램·자료는 ~/ShopAuto 에 그대로 남음).  실행: bash ~/ShopAuto/app/uninstall_site.sh
launchctl bootout "gui/$(id -u)/com.shopauto.site" 2>/dev/null || launchctl unload "$HOME/Library/LaunchAgents/com.shopauto.site.plist" 2>/dev/null
rm -f "$HOME/Library/LaunchAgents/com.shopauto.site.plist"
lsof -ti tcp:8501 2>/dev/null | xargs kill 2>/dev/null
lsof -ti tcp:8502 2>/dev/null | xargs kill 2>/dev/null
echo "자동 실행을 껐어요. 자료는 ~/ShopAuto/app 에 그대로 있어요."
