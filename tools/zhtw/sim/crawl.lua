-- 開遍主插件各頁，把顯示過的文字記進 LOG、錯誤記進 EVERR。由 sim.py 載入，mock.lua 先建好假的客戶端。
-- CASE：main 主視窗與斜線指令，list 副本列表與搜尋，det 各副本詳情（PART／PARTS 分批），raid 團本詳情
local ns=DF_NS local U,DG,M,RG=ns.DungeonUI,ns.DungeonDG,ns.MapModule,ns.DungeonDG.RG local STAT={}
local OWN={} for _,f in ipairs{"MainFrame","DungeonUI","MapUI","Hui","UpdatePopup","ForeverSkin","Core","ModulePaint","AboutSupport","RouteDraw","MapAreaDraw"} do OWN["DungeonsForever/Core/"..f..".lua"]=true end
local function try(n,f,...) if not f then return end local ok,e=pcall(f,...) if not ok then EVERR[#EVERR+1]=n..": "..tostring(e) end return e end
UnitGUID=function() return "Player-1" end
local function Settle(n) for i=1,(n or 2) do NOW=NOW+1 FLUSH(400) UPD(0.3) end end
-- 選單：列出並可執行
local depth=0
local function Items(items,run) for _,i in ipairs(items or {}) do if type(i)=="table" then RAWLOG("Menu",i.text) RAWLOG("Menu",i.tip) RAWLOG("Menu",i.desc) RAWLOG("Menu",i.title) if type(i.menu)=="table" then Items(i.menu) end if type(i.items)=="table" then Items(i.items) end end end end
LASTMENU=nil ns.hui.ShowMenu=function(items) if type(items)=="function" then items=items() end LASTMENU=items Items(items) end
local seen={} local clicks=0
local function isown(o) local s=rawget(o,"__scripts") if not s then return end local f=s.OnClick or s.OnEnter or s.OnMouseUp or s.OnMouseDown if not f then return end if OWN[debug.getinfo(f,"S").source:sub(2)] then return s end end
local function Hover(all) for i=1,#OBJ do local o=OBJ[i] local s=isown(o) if s and s.OnEnter and o.__shown and (all or not seen[o]) then seen[o]=true try("enter",s.OnEnter,o) if s.OnLeave then try("leave",s.OnLeave,o) end end end end
local function Click(filter,btns) local n=#OBJ for i=1,n do local o=OBJ[i] local s=isown(o) if s and o.__shown and s.OnClick and debug.getinfo(s.OnClick,"S").source:find(filter,1,true) then for _,b in ipairs(btns or {"LeftButton"}) do clicks=clicks+1 try("click "..filter..debug.getinfo(s.OnClick,"S").linedefined,s.OnClick,o,b,false) end end end FLUSH(400) end
local MODE=CASE or "all"
local list=ns.DungeonData.dungeons
ns.TalentSimFrame.__shown=false for _,o in ipairs(OBJ) do if rawget(o,"__name")=="DungeonsForeverFrame" then o.__shown=false end end
STAT[#STAT+1]="F="..tostring(ns.TalentSimFrame and ns.TalentSimFrame.__name)
ns.Open() Settle(4) ns.TalentSimFrame:Hide() ns.TalentSimFrame:Show() Settle(6)
STAT[#STAT+1]="built="..tostring(U.built).." list="..tostring(U.dungeonBuilt)
local function Main()
  try("about",ns.ShowAbout) Settle() Hover(true) for i=1,#OBJ do local o=OBJ[i] local s=isown(o) if s and s.OnMouseUp and o.__shown then try("mu",s.OnMouseUp,o,"LeftButton") end end Settle()
  try("about",ns.ShowAbout) Settle()
  try("tip",ns.OpenTipSettings) Settle() Hover(true)
  try("stack",ns.LayoutSettingsStack) try("upd",ns.ShowUpdatePopup) try("upd2",ns.ShowUpdatePopup,true) Settle() Hover(true)
  try("chip",ns.OpenChipCalib) Hover(true)
  for _,k in ipairs{"Dungeons","Raids","Professions","Explore","Collections","Factions","Bis","Tier","PvP","Gear","QuestSearch"} do try("page "..k,ns.OpenPage,k) RAWLOG("Perf",ns.OpenPerf and ns.OpenPerf.name) Settle(1) end ns.OpenPage("Dungeons") Settle(1)
  Hover(true) Click("Core/MainFrame",{"LeftButton","RightButton"}) Settle() Hover(true)
  for _,m in ipairs{"","x","对齐","卡片","chip","rank","rankcheck","rankdebug","動作條","動作條","fb","tb","zy","ts","hp","wm","bis","zn","副本","团本","专业","藏品","声望","配装","指南","對齊","團本","專業","收藏","聲望","配裝","指南","hint off","模拟 off","待办"} do try("df "..m,SlashCmdList.DUNGEONSFOREVER,m) RAWLOG("Sub",tostring(U.curSub)) end
  local sr=ns.SpellRankUI ns.SpellRankUI=nil local s2=ns.SpellRank ns.SpellRank=nil local zh=ns.ZoneHint ns.ZoneHint=nil for _,m in ipairs{"rank","rankcheck","rankdebug","hint"} do try("df",SlashCmdList.DUNGEONSFOREVER,m) end ns.SpellRankUI,ns.SpellRank,ns.ZoneHint=sr,s2,zh
  local f=ns.IsForever ns.IsForever=false try("df",SlashCmdList.DUNGEONSFOREVER,"zy") ns.IsForever=f
  try("lang",SlashCmdList.DUNGEONSFOREVERLANG,"") local al=ns.AddonLoaded ns.AddonLoaded=function() return false end try("lang",SlashCmdList.DUNGEONSFOREVERLANG,"") ns.AddonLoaded=al DF_CN_FORCE=nil
  for _,k in ipairs{"DUNGEONSFOREVERDIAG","DUNGEONSFOREVERCPU"} do try(k,SlashCmdList[k],"") Settle() end
  for _,m in ipairs{"","fast","slow","eco","std","max","1","2","3","x"} do try("spd",SlashCmdList.DUNGEONSFOREVERSPEED,m) end
  for _,m in ipairs{"demo","off",""} do try("gate",SlashCmdList.DUNGEONSFOREVERGATE,m) Settle() end
  try("mem",SlashCmdList.DFMEMLUA,"")
  for _,m in ipairs{"","x","ragefire_chasm","ragefire_chasm done","stratholme_main ready","stratholme_main active","scholomance none","off"} do try("sim",SlashCmdList.DUNGEONSFOREVERQUESTSIM,m) end
  for _,m in ipairs{"","cal","add","click","on","off","debug","rgnauto","rgn 1","rgn","clear","mark 1","cal 2","click 2","stop"} do try("pos",SlashCmdList.DFPOS,m) end
  for _,w in ipairs{"toggleTalentTab"} do try(w,ns[w]) end
  for k,f in pairs(ns) do if type(f)=="function" and tostring(k):find("^Set.*Enh") then try(k,f,true) try(k,f,false) end end
end
local function Search()
  local eb for i=1,#OBJ do local o=OBJ[i] if o.__kind=="EditBox" and o.__scripts.OnTextChanged and debug.getinfo(o.__scripts.OnTextChanged,"S").source:find("Core/DungeonUI",1,true) then eb=o end end
  SEARCH={} for _,q in ipairs(QUERY or {}) do if eb then eb:SetText(q) eb.__scripts.OnTextChanged(eb,true) Settle(1) end local n=0 for _,d in ipairs(list) do if not d.noList and DG.NameHit(d,string.lower(q)) then n=n+1 end end SEARCH[#SEARCH+1]=q.."="..n end if eb then eb:SetText("") eb.__scripts.OnTextChanged(eb,true) end Settle() end
local function List() for _,lv in ipairs{5,18,30,45,60} do LEVEL=lv DG.BuildList() Settle(2) end Hover(true) Click("Core/DungeonUI",{"LeftButton"}) Settle() end
local function Quests(d)
  U:SetDungeonTab("quest") Settle(1)
  for _,sd in ipairs{"A","H"} do U:SetQuestSide(sd) for _,k in ipairs{"todo","all"} do U:SetQuestFilter(k) end
    U.dungeonQFlow=true U:RenderQuestDetail() 
    local sec=DG.QuestFlow(d) and DG.CurQuestFlow(d) if sec then for _,s in ipairs(sec.sec) do for _,st in ipairs(s.st) do RAWLOG("Chat",DG.FlowStepText(st)) end end end
    U.dungeonQFlow=nil Settle(1) Hover(false)
    for qi,q in ipairs(DG.QuestList(d)) do U:SelectDungeonQuest(q[1]) if qi%3==0 then Settle(1) end try("qtip",DG.ShowQuestTip,GameTooltip,q) if q[1]%2==0 then NOTITLE=true end try("qtip",DG.ShowQuestTip,GameTooltip,q) NOTITLE=false for _,pid in ipairs(type(q[9])=="table" and q[9] or {}) do try("oq",DG.OpenQuest,pid) end Hover(false) end end
  try("so",U.SetQuestShowDone,U,true) try("so",U.SetQuestShowDone,U,false) end
local function Guide(d) U:SetDungeonTab("guide") Settle(1) Hover(true)
  local g=(ns.DungeonGuide or {})[d.id] if not (g and g.bosses) then return end
  for i=1,#g.bosses do if g.bosses[i].skills then for _,t in ipairs(DG.RG_TABS) do DG.RG_BOSS[d.id]=i RG.OnTab(t) for p=1,4 do DG.RG_PAGE=p U:RenderDungeonGuide() end if t=="skill" then for n,h in pairs(U.dungeonGuidePool.card or {}) do if h.body and h.body.rgHits then for _,x in ipairs(h.body.rgHits) do ICON=(ICON or 0)+(x.__sid and 1 or 0) end end end end end RG.OpenBossMenu(GameTooltip,d,g)
     for _,k in ipairs(DG.GUIDE_NAV) do for _,r in ipairs(try("pane",DG.GuidePaneRows,g.bosses[i],k,d.id) or {}) do RAWLOG("Pane",r.t) RAWLOG("Pane",r.nm) end end end end
  if DG.GuideNavCard then try("nav",DG.GuideNav,0) try("tabs",DG.GuideTabs,DG.guideNavCard,d.id,#g.bosses,1,0) end Hover(true) end
local function Loot(d) for _,v in ipairs{"list","card"} do U:SetDungeonTab("loot") U:SetLootView(v) Settle(1) for _,e in ipairs{true,false} do U:SetLootEquipOnly(e) end for _,k in ipairs(DG.FILTERS) do U:SetDungeonFilter(k) end U:SetDungeonFilter("all") Settle(1) DG.OpenLootBossMenu(GameTooltip) for _,it in ipairs(LASTMENU or {}) do if it.func then try("bossmenu",it.func) end end U:SetLootBoss(nil) DG.OpenLootTypeMenu(GameTooltip) DG.ApplyLootDropdownChrome() Hover(false) end U:SetLootView("list") end
local function Map(d) U:SetDungeonTab("map") Settle(2) local fr=U.dungeonMapFrame
  local ls=M.LayersFor(d.id) or {} for i=1,math.max(1,#ls) do try("layer",M.SetLayer,i) Settle(1) Hover(true) for i2=1,#OBJ do local o=OBJ[i2] if rawget(o,"__kind")=="Button" and o.__shown and rawget(o,"__scripts").OnEnter and debug.getinfo(o.__scripts.OnEnter,"S").source:find("Core/MapUI") then end end end
  for _,b in ipairs(M.BossesFor(d.id) or {}) do try("sel",M.Select,b.en) Settle(1) Hover(false) end try("list",M.ShowList)
  try("pin",M.ShowPinMenu,GameTooltip) try("rm",M.ShowRouteMenu,GameTooltip) try("rs",M.ShowRouteSetMenu,GameTooltip) try("qp",M.QuestPinPanel) end
if MODE=="main" or MODE=="all" then Main() end
if MODE=="list" or MODE=="all" then ns.OpenPage("Dungeons") Search() List() end
if MODE=="det" or MODE=="all" then ns.OpenPage("Dungeons") LEVEL=55
 for i,d in ipairs(list) do if (not PART) or (i%PARTS==PART) then CLASS=i%2==0 and "WARLOCK" or "PALADIN" ns.ShowDungeonDetail(d.id) Settle(1) Loot(d) Quests(d) Guide(d) Map(d) Click("Core/MapUI",{"LeftButton","RightButton"}) ns.ShowDungeonDetail(d.id) Settle(1) if i%6<PARTS then Hover(true) Click("Core/DungeonUI",{"LeftButton"}) end end end end
if MODE=="raid" then local RU=ns.RaidModule local keys={} for k in pairs(RU.DETAILS) do if RU.DungeonRec(k) then keys[#keys+1]=k end end table.sort(keys)
 for _,n in ipairs(keys) do local d=RU.DungeonRec(n) CLASS="PALADIN" RU.OpenDetail(n) Settle(2) try("L",Loot,d) try("Q",Quests,d) try("G",Guide,d) try("M",Map,d) Hover(true) STAT[#STAT+1]="raid "..tostring(d.id) end end
return table.concat(STAT," ").." 物件 "..#OBJ.." 點擊 "..clicks.." 技能圖示 "..tostring(ICON).." 搜尋 "..table.concat(SEARCH or {},",")
