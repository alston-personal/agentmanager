---
name: iftv_production_pipeline
description: IF TV 影視製作 6 人劇組標準協作流水線（製片→編劇→美術→導演→後期→影評人盲審），強制原著正文核對、原生比例構圖、Google Flow 原生口型發聲與盲審門禁。
---

# IF TV 影視製作 6 人劇組標準流水線

凡將小說／原創故事改編為 IF TV 預告片、微短劇或影集，**必須依序呼叫以下 6 位劇組角色協作完成**，嚴禁由單一角色跳過步驟或直接交付未經影評人盲審的半成品。

## 劇組角色與交接順序

1. **製片人（`iftv-producer`）** — `.agent/roles/instances/iftv_producer.md`
   - 鎖定畫幅比例（手機微短劇一律原生 **9:16**；橫屏正片 **16:9**，嚴禁 16:9 硬裁 9:16）、每集時長與 Google Flow 點數預算。
2. **首席編劇（`iftv-screenwriter`）** — `.agent/roles/instances/iftv_screenwriter.md`
   - **強制深讀原著正文**（嚴禁只看大綱腦補），產出分集大綱、3 段黃金節奏（冷開場 → 反轉 → 結尾 Hook）與精煉可配音口語台詞。
3. **美術造型指導（`iftv-art-director`）** — `.agent/roles/instances/iftv_art_director.md`
   - 對接 `ip-genome-studio` 與 `aesthetic_director_venus`，產出 Visual Bible、角色定裝照（Reference Sheets）與 Negative Locks，並預先規避平台安全審查退件（如過激血跡）。
4. **總導演（`iftv-director`）** — `.agent/roles/instances/iftv_director.md`
   - 依原著正文與劇本產出逐鏡分鏡表，嚴格把關微表情、傷勢／包紮、道具與前景／背景遮擋層次，並執行 `/home/ubuntu/if-tv-station/docs/DIRECTOR_QUALITY_GATE.md`。
5. **影音後期技術總監（`iftv-post-engineer`）** — `.agent/roles/instances/iftv_post_engineer.md`
   - 使用 `scripts/google_flow_image_to_video_user.py` 走 Google Flow「圖像轉動畫」產出真實動態影片（嚴禁以靜態圖 `zoompan` 充數）。
   - 有台詞鏡頭必須在 Prompt 明確指定原生中文口型發聲；後製剪接必須保留原生人聲軌（`0:a`/`1:a`），背景音效僅以低音量疊加。
6. **獨立影評人／品管官（`iftv-critic`）** — `.agent/roles/instances/iftv_critic.md`
   - 獨立盲審成片：核對原著細節、表情準確度、前景遮擋、口型與聲音同步、結尾 Hook 強度。**FAIL 直接打回對應角色重做，PASS 方可交付使用者。**

## 記憶沉澱原則
- 每次退件或新踩坑教訓，必須寫入對應角色於 `/home/ubuntu/agent-data/personas/iftv-<role>/memory/LESSONS.md`，確保跨對話持續進化。
