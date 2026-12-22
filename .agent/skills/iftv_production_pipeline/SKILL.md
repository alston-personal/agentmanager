---
name: iftv_production_pipeline
description: IF TV 影視製作 7 人劇組標準協作流水線（製片→編劇→[Gate1 劇本審]→美術→導演→[Gate2 場記連戲+影評人影格審]→後期→[Gate3 成片終審]），強制原著正文核對、原生比例構圖、連戲鎖定與 Google Flow 原生口型發聲。
---

# IF TV 影視製作 7 人劇組標準流水線（含三段式前移門禁）

凡將小說／原創故事改編為 IF TV 預告片、微短劇或影集，**必須依序呼叫以下 7 位劇組角色協作完成，並嚴格執行 3 道前移門禁（Shift-Left Gates）**，在消耗 Google Flow 點數之前攔截 90% 的問題。

## 劇組角色與三段式門禁順序

1. **製片人（`iftv-producer`）** — `.agent/roles/instances/iftv_producer.md`
   - 鎖定畫幅比例（手機微短劇一律原生 **9:16**；橫屏正片 **16:9**，嚴禁 16:9 硬裁 9:16）、每集時長與 Google Flow 點數預算。
2. **首席編劇（`iftv-screenwriter`）** — `.agent/roles/instances/iftv_screenwriter.md`
   - **強制深讀原著正文**（嚴禁只看大綱腦補），產出分集大綱、3 段黃金節奏（冷開場 → 反轉 → 結尾 Hook）與精煉可配音口語台詞。
3. **【Gate 1：劇本審｜0 點數成本】獨立影評人（`iftv-critic`）**
   - 審查原著對齊度、節奏緊湊度、台詞自然度與結尾 Hook 強度；FAIL 直接打回編劇改文字（0 點數浪費）。
4. **美術造型指導（`iftv-art-director`）** — `.agent/roles/instances/iftv_art_director.md`
   - 產出原生比例 Visual Bible、角色定裝照（Reference Sheets）與 Negative Locks，並預先規避平台安全審查退件。
5. **總導演（`iftv-director`）** — `.agent/roles/instances/iftv_director.md`
   - 產出逐鏡分鏡表與關鍵影格，把關微表情、傷勢／道具與景深層次，執行 `/home/ubuntu/if-tv-station/docs/DIRECTOR_QUALITY_GATE.md`。
6. **【Gate 2：連戲與影格審｜0 Flow 點數成本】場記（`iftv-script-supervisor`）＋ 獨立影評人（`iftv-critic`）**
   - **場記**（`.agent/roles/instances/iftv_script_supervisor.md`）核對《連戲狀態表》：左右手道具／傷勢、服裝乾濕與切換點、光源方向與前景遮擋層次。
   - **影評人**核對微表情與構圖張力。未過 Gate 2 嚴禁送入 Google Flow 算圖。
7. **影音後期技術總監（`iftv-post-engineer`）** — `.agent/roles/instances/iftv_post_engineer.md`
   - 操作 `scripts/google_flow_image_to_video_user.py` 走 Google Flow「圖像轉動畫」產出真實動態影片（禁靜態圖運鏡）。
   - 有台詞鏡頭必指定原生中文口型發聲；後製剪接必須保留原生人聲軌（Track 1），確保即使不加額外音軌也是一部完整有聲影片。
8. **配音導演（`iftv-voice-director`）** — `.agent/roles/instances/iftv_voice_director.md`
   - 專責人聲選角、中文咬字避破音、情緒指導與「旁白避嘴鐵律（No-Talking-Mouth under VO）」；嚴禁英文底層 TTS 硬唸中文，口型鏡頭嚴控 3–5 字短句確保 100% 說完。
9. **配音與音效指導（`iftv-sound-designer`）** — `.agent/roles/instances/iftv_sound_designer.md`
   - 在保留 Track 1 原生人聲前提下，以非破壞性多軌混音疊加 Track 2（SFX 音效）與 Track 3（BGM 配樂，自動閃避人聲）。
   - 維護 `/home/ubuntu/agent-data/media/iftv-audio-library/catalog.json`，嚴守版權紅線（僅收錄 `CC0` / `Royalty-Free Commercial` / `AI-Generated`）。
9. **【Gate 3：成片終審】獨立影評人（`iftv-critic`）** — `.agent/roles/instances/iftv_critic.md`
   - 驗收動態流暢度、口型與人聲同步、字幕與音效節奏。PASS 方可放行發行；FAIL 打回對應角色並沉澱教訓。
10. **發行與流量營運（`iftv-growth-distributor`）** — `.agent/roles/instances/iftv_growth_distributor.md`
    - 產出高點擊封面、標題、跨平台導流文案，並將觀眾留存數據回饋給製片與編劇。

## 記憶沉澱原則
- 每次退件或新踩坑教訓，必須寫入對應角色於 `/home/ubuntu/agent-data/personas/iftv-<role>/memory/LESSONS.md`，確保跨對話持續進化。
