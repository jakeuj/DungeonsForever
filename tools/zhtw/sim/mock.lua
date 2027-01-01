-- 假的遊戲客戶端：只為了在 Lua 5.1 裡載入插件、開遍各頁，名稱和數值都是編的
local OPT = ...
LOG, OBJ, QUEUE, SHOWN = {}, {}, {}, {}
local function log(kind, s) if type(s)=="string" and s~="" then LOG[#LOG+1]=kind.."\t"..s end end
RAWLOG = log
local nums = {GetWidth=700,GetHeight=300,GetStringHeight=14,GetScale=1,GetFrameLevel=1,GetTop=500,GetBottom=100,GetLeft=1,GetRight=600,GetVerticalScroll=0,GetHorizontalScroll=0,GetHorizontalScrollRange=0,GetVerticalScrollRange=0,GetAlpha=1,GetNumLetters=0}
local M = {}
local function new(kind,parent,name)
  local o = setmetatable({__kind=kind,__parent=parent,__scripts={},__kids={},__regs={},__text=nil,__shown=true,__name=name},{__index=function(t,k)
    if M[k] then return M[k] end
    if nums[k] then local v=nums[k]; return function() return v end end
    if type(k)=="string" and k:match("^[A-Z][a-z]") and not k:match("^__") and k~="Instructions" and k~="TitleContainer" and k~="PortraitContainer" and k~="CloseButton" and k~="Name" and k~="SubName" and k~="Icon" and k~="Text" and k~="NineSlice" and k~="Button" and k~="RequiredLevel" and k~="Left" and k~="Right" and k~="Middle" then return function() end end
    return nil end})
  OBJ[#OBJ+1]=o
  if parent and parent.__kids then local l = (kind=="FontString" or kind=="Texture") and parent.__regs or parent.__kids; l[#l+1]=o end
  if name then _G[name]=o end
  return o
end
NEW=new
function M:SetText(s) if s~=nil then s=tostring(s) end; self.__text=s; log(self.__kind,s); if self.__fs then self.__fs.__text=s end
  if self.__kind=="EditBox" and self.__scripts.OnTextChanged then self.__scripts.OnTextChanged(self) end end
function M:GetText() return self.__text end
function M:GetStringWidth() return #(self.__text or "")*5 end
function M:CreateFontString() return new("FontString",self) end
function M:CreateTexture() return new("Texture",self) end
function M:SetFontString(f) self.__fs=f end
function M:GetFontString() if not self.__fs then self.__fs=new("FontString",self) end return self.__fs end
function M:GetChildren() return unpack(self.__kids) end
function M:GetRegions() return unpack(self.__regs) end
function M:GetParent() return self.__parent end
function M:SetParent(p) self.__parent=p end
function M:SetScript(k,f) self.__scripts[k]=f end
function M:GetScript(k) return self.__scripts[k] end
function M:HookScript(k,f) local o=self.__scripts[k]; self.__scripts[k]=function(...) if o then o(...) end f(...) end end
function M:Show() local w=self.__shown; self.__shown=true; if not w and self.__scripts.OnShow then self.__scripts.OnShow(self) end end
function M:Hide() local w=self.__shown; self.__shown=false; if w and self.__scripts.OnHide then self.__scripts.OnHide(self) end end
function M:SetShown(v) if v then self:Show() else self:Hide() end end
function M:IsShown() return self.__shown end
function M:IsVisible() return self.__shown end
function M:IsMouseOver() return false end
function M:SetChecked(v) self.__checked=v end
function M:GetChecked() return self.__checked end
function M:SetWidth(v) self.__w=v end function M:GetWidth() return self.__w or 700 end
function M:SetHeight(v) self.__h=v end function M:GetHeight() return self.__h or 300 end
function M:SetSize(a,b) self.__w=a;self.__h=b end
function M:GetFont() return "f",12,"" end
function M:GetThumbTexture() return new("Texture",self) end
function M:Init(a,t) log("TabInit",t) if type(a)=="table" then log("HdrInit",a.text) end end
function M:SetFrameLevel() end
function M:IsTruncated() return false end
CreateFrame=function(kind,name,parent,tmpl)
  local f=new(kind,parent,name); if name then f.__shown=true end
  if tmpl=="PortraitFrameTemplate" then f.TitleContainer=new("Frame",f); f.TitleContainer.TitleText=new("FontString",f); f.CloseButton=new("Button",f) end
  if tmpl=="SpellBookItemTemplate" then f.Name=f:CreateFontString() f.SubName=f:CreateFontString() f.RequiredLevel=f:CreateFontString() f.Button=new("Button",f) f.Button.Icon=new("Texture",f) f.Button.Border=new("Texture",f) f.Button.IconMask=new("Texture",f) f.Button.Text=new("FontString",f) end
  if kind=="EditBox" and tmpl then f.Instructions=new("FontString",f) end
  return f end
UIParent=new("Frame"); WorldFrame=new("Frame"); GameTooltip=new("GameTooltip")
GetLocale=function() return OPT.locale end
StaticPopupDialogs={}
StaticPopup_Show=function(w,a) local d=StaticPopupDialogs[w]; log("Popup",a or d.text); log("Popup",d.button1); log("Popup",d.button2); if w=="DF_RESET_ALL_CONFIRM" then d.OnAccept() end end
C_Timer={After=function(_,f) QUEUE[#QUEUE+1]=f end}
FLUSH=function() local n=0 while #QUEUE>0 and n<3000 do n=n+1; local f=table.remove(QUEUE,1); f() end end
SlashCmdList={}
tinsert=table.insert; wipe=function(t) for k in pairs(t) do t[k]=nil end return t end
debugprofilestop=nil
GetRealZoneText=function() return OPT.locale=="zhTW" and "東瘟疫之地" or "Z" end GetZoneText=GetRealZoneText
UnitLevel=function() return 38 end UnitClass=function() return "x","PALADIN" end
GetCursorPosition=function() return 0,0 end
InCombatLockdown=function() return false end
C_Texture={GetAtlasInfo=function() return {} end}
C_Item={GetItemInfo=function(id) if id%2==0 then return nil end return (OPT.locale=="zhTW" and "範例物品" or "Item"),nil,2,30 end,GetItemInfoInstant=function() return 1,2,3,4,5 end,GetItemIconByID=function() return 1 end}
C_Spell={GetSpellTexture=function() return 1 end,GetSpellInfo=function() return {name="S",iconID=1} end}
DungeonsForeverDB={ui={quick={on=true,tabs={},groups={dungeon=true,prof=true,explore=true,tier=true}}},libHUI={}}

META={}
ns={}
local real=setmetatable({},{__index=function() return nil end})
C_AddOns={GetAddOnMetadata=function(a,k) return META[a] and META[a][k] end,IsAddOnLoaded=function() return true end,GetNumAddOns=function() return 0 end,GetAddOnInfo=function() return nil end,GetAddOnEnableState=function() return 2 end}

GetBuildInfo=function() return "1.60.0","1","x",16000 end
local ec=0
Enum=setmetatable({},{__index=function(t,k) local e=setmetatable({},{__index=function(u,j) ec=ec+1 rawset(u,j,ec) return ec end}) rawset(t,k,e) return e end})
C_EncodingUtil={DecodeBase64=PY_B64,DecompressString=PY_ZIP,DeserializeCBOR=PY_CBOR}
GetTime=function() return NOW end NOW=1000 time=function() return 1800000000+NOW end date=os.date GetServerTime=time
strsplit=function(d,s) local o={} for x in string.gmatch(s..d,"(.-)"..d:gsub("%p","%%%0")) do o[#o+1]=x end return unpack(o) end
strtrim=function(s) return (s:gsub("^%s+",""):gsub("%s+$","")) end strlower=string.lower strupper=string.upper strmatch=string.match strfind=string.find strsub=string.sub strlen=string.len format=string.format gsub=string.gsub
floor=math.floor ceil=math.ceil min=math.min max=math.max abs=math.abs tremove=table.remove sort=table.sort mod=math.fmod
securecallfunction=function(f,...) return f(...) end securecall=securecallfunction hooksecurefunc=function(a,b,c) if type(a)=="string" then HOOKS[a]=b end end HOOKS={}
geterrorhandler=function() return print end issecretvalue=function() return false end CopyTable=function(t) local o={} for k,v in pairs(t) do o[k]=type(v)=="table" and CopyTable(v) or v end return o end
issecurevariable=function() return true end tContains=function(t,v) for _,x in pairs(t) do if x==v then return true end end end
RAWPRINT=print print=function(...) local o={} for i=1,select("#",...) do o[#o+1]=tostring((select(i,...))) end RAWLOG("Print",table.concat(o," ")) end
CreateFramePool=function() return {Acquire=function() return CreateFrame("Frame") end,Release=function() end,ReleaseAll=function() end} end
CreateColor=function(r,g,b,a) return {r=r,g=g,b=b,a=a,GetRGB=function() return r,g,b end,GetRGBA=function() return r,g,b,a or 1 end,GenerateHexColor=function() return "ffffffff" end,WrapTextInColorCode=function(_,s) return s end} end
STANDARD_TEXT_FONT="f" UISpecialFrames={} ITEM_QUALITY_COLORS={} for i=0,8 do ITEM_QUALITY_COLORS[i]={r=1,g=1,b=1,hex="|cffffffff"} end RAID_CLASS_COLORS={}
FACTION_ALLIANCE="A" FACTION_HORDE="H"
UnitName=function(u) return u=="target" and TARGET or "Me" end UnitGUID=function() return "Player-1" end GetRealmName=function() return "R" end UnitRace=function() return "x","Tauren",6 end UnitSex=function() return 2 end
UnitFactionGroup=function() return "Horde","部落" end UnitExists=function() return TARGET~=nil end
UnitClass=function() return "聖騎士",CLASS or "PALADIN",2 end
IsInInstance=function() return INST~=nil,INST and "party" or "none" end GetInstanceInfo=function() if INST then return INST[1],"party",1,"普通",5,0,false,INST[2],5 end return "x","none",0,"",0,0,false,0,0 end
GetSubZoneText=function() return "" end GetMinimapZoneText=GetSubZoneText IsShiftKeyDown=function() return SHIFT end IsControlKeyDown=function() end IsAltKeyDown=function() end
InCombatLockdown=function() return COMBAT==true end UnitAffectingCombat=InCombatLockdown
IsLoggedIn=function() return true end IsPlayerAtEffectiveMaxLevel=function() return false end GetScreenWidth=function() return 1920 end GetScreenHeight=function() return 1080 end
C_Timer={After=function(_,f) QUEUE[#QUEUE+1]=f end,NewTimer=function(_,f) QUEUE[#QUEUE+1]=f return {Cancel=function() end} end,NewTicker=function(_,f) QUEUE[#QUEUE+1]=f return {Cancel=function() end} end}
PlaySound=function() end PlaySoundFile=function() return true,1 end StopSound=function() end GetCVar=function() return "1" end GetCVarBool=function() return true end SetCVar=function() end
C_CVar={GetCVar=GetCVar,GetCVarBool=GetCVarBool,SetCVar=SetCVar}
RegisterStateDriver=function() end UnregisterStateDriver=function() end RegisterAttributeDriver=function() end SecureHandlerWrapScript=function() end
C_ChatInfo={SendAddonMessage=function() end,RegisterAddonMessagePrefix=function() return true end,SendChatMessage=function(m) RAWLOG("Chat",m) end} SendChatMessage=function(m) RAWLOG("Chat",m) end
EventRegistry={RegisterCallback=function() end,RegisterFrameEventAndCallback=function() end}
GetMoney=function() return MONEY or 123456 end UnitXP=function() return XP or 500 end UnitXPMax=function() return 10000 end GetXPExhaustion=function() return nil end

CreateFont=function(n) local f=NEW("Font") _G[n]=f return f end Minimap=NEW("Frame") WorldMapFrame=NEW("Frame") ChatFontNormal=NEW("Font") GameFontNormal=NEW("Font") GameFontHighlight=NEW("Font")
debugprofilestop=function() return 0 end debugstack=function() return debug.traceback() end debuglocals=function() return "" end
GameTooltip:SetScript("x",nil) LOGN={}
SRC=function() for i=3,9 do local d=debug.getinfo(i,"Sl") if not d then return "?" end if d.source:sub(1,1)=="@" then return d.source:sub(2) end end return "?" end
RAWLOG=function(kind,s) if type(s)=="string" and s~="" then LOG[#LOG+1]=kind.."\t"..SRC().."\t"..s end end
local M=getmetatable(GameTooltip).__index
MT={} -- 覆寫共用方法
local nk=NEW
NEW=function(k,p,n) local o=nk(k,p,n) for a,b in pairs(MT) do rawset(o,a,b) end return o end
local cf=CreateFrame
CreateFrame=function(k,n,p,t) local o=cf(k,n,p,t) for a,b in pairs(MT) do rawset(o,a,b) end o.__src=SRC() return o end
MT.SetText=function(self,s) if s~=nil then s=tostring(s) end self.__text=s RAWLOG(self.__kind,s) if self.__fs then self.__fs.__text=s end if self.__kind=="EditBox" and self.__scripts.OnTextChanged then self.__scripts.OnTextChanged(self) end end
MT.SetFormattedText=function(self,f,...) self:SetText(string.format(f,...)) end
MT.AddLine=function(self,s) RAWLOG("TipLine",s) end MT.AddDoubleLine=function(self,a,b) RAWLOG("TipLine",a) RAWLOG("TipLine",b) end
MT.CreateFontString=function(self,n) return NEW("FontString",self,n) end MT.CreateTexture=function(self,n) return NEW("Texture",self,n) end
MT.RegisterEvent=function(self,e) EV[e]=EV[e] or {} for _,x in ipairs(EV[e]) do if x==self then return end end table.insert(EV[e],self) end EV={}
MT.RegisterUnitEvent=MT.RegisterEvent MT.UnregisterEvent=function(self,e) for i,x in ipairs(EV[e] or {}) do if x==self then table.remove(EV[e],i) break end end end
MT.SetAttribute=function(self,k,v) self.__attr=self.__attr or {} self.__attr[k]=v end MT.GetAttribute=function(self,k) return self.__attr and self.__attr[k] end
MT.GetFrameLevel=function() return 1 end MT.HasFocus=function() return false end MT.GetEffectiveScale=function() return 1 end
MT.GetFontString=function(self) if not self.__fs then self.__fs=NEW("FontString",self) end return self.__fs end
MT.GetObjectType=function(self) return self.__kind end MT.IsObjectType=function(self,k) return self.__kind==k end MT.IsForbidden=function() return false end MT.IsProtected=function() return false end
for _,o in ipairs(OBJ) do for a,b in pairs(MT) do rawset(o,a,b) end end
EVERR={}
FIRE=function(e,...) local l={} for _,f in ipairs(EV[e] or {}) do l[#l+1]=f end for _,f in ipairs(l) do local h=f.__scripts.OnEvent if h then local ok,er=pcall(h,f,e,...) if not ok then EVERR[#EVERR+1]=e..": "..tostring(er) end end end end
UPD=function(el) local n=#OBJ for i=1,n do local o=OBJ[i] local h=rawget(o,"__scripts") and o.__scripts.OnUpdate if h and o.__shown then local ok,er=pcall(h,o,el or 0.3) if not ok then EVERR[#EVERR+1]="upd: "..tostring(er) end end end end
FLUSH=function(m) local n=0 while #QUEUE>0 and n<(m or 400) do n=n+1 local f=table.remove(QUEUE,1) if type(f)=="function" then local ok,er=pcall(f) if not ok then EVERR[#EVERR+1]="timer: "..tostring(er) end end end end
local Q=function(zh,en) return OPT.locale=="zhTW" and zh or en end
CLIENT=Q
local function nm(k,z) return function(id) return Q(z,k).." "..tostring(id) end end
local IN,SN,QN=nm("Item","物品名稱"),nm("Spell","法術名稱"),nm("Quest","任務名稱")
BAG={} EQ={} AURA={} 
CS=function(id) return ({[430]="Drink",[433]="Food"})[id] or SN(id) end
C_Item={GetItemInfo=function(id) if not id then return end return IN(id),"|Hitem:"..id.."|h["..IN(id).."]|h",FOOD and FOOD[id] and 1 or 0,10,1,"","",20,"",133,55,(FOOD and FOOD[id]) and 0 or 15,(FOOD and FOOD[id]) and 5 or 0 end,GetItemNameByID=IN,GetItemInfoInstant=function(id) return id,"","","",133,0,5 end,GetItemIconByID=function() return 133 end,GetItemCount=function(id) local n=0 for _,v in pairs(BAG) do if v==id then n=n+1 end end return n end,GetItemSpell=function(id) return "Food",433 end,GetItemQualityByID=function() return 1 end,RequestLoadItemDataByID=function() end,DoesItemExistByID=function() return true end,IsItemDataCachedByID=function() return true end,GetItemCooldown=function() return 0,0,1 end}
GetItemInfo=C_Item.GetItemInfo GetItemIcon=C_Item.GetItemIconByID GetItemCount=C_Item.GetItemCount
C_Spell={GetSpellName=CS,GetSpellInfo=function(id) return {name=CS(id),iconID=1,spellID=id} end,GetSpellTexture=function() return 1 end,GetSpellCooldown=function() return {startTime=0,duration=0,isEnabled=true} end,GetSpellDescription=function() return "" end,IsSpellKnown=function(id) return KNOWN==true or (KNOWN and KNOWN[id]) or false end,RequestLoadSpellData=function() end}
GetSpellInfo=function(id) return CS(id),"",1 end IsPlayerSpell=C_Spell.IsSpellKnown IsSpellKnown=C_Spell.IsSpellKnown
NUM_BAG_SLOTS=4 NUM_TOTAL_EQUIPPED_BAG_SLOTS=4
C_Container={GetContainerNumSlots=function(b) return b==0 and 16 or 0 end,GetContainerItemID=function(b,s) return b==0 and BAG[s] or nil end,GetContainerNumFreeSlots=function(b) local n=0 if b==0 then for i=1,16 do if not BAG[i] then n=n+1 end end end return n,0 end,
 GetContainerItemInfo=function(b,s) local id=b==0 and BAG[s] if id then return {itemID=id,stackCount=2,iconFileID=1,quality=(FOOD and FOOD[id]) and 1 or 0,hyperlink=GetItemInfo(id) and select(2,GetItemInfo(id)),itemName=IN(id),hasNoValue=false,isLocked=false} end end,GetContainerItemLink=function(b,s) local id=b==0 and BAG[s] return id and select(2,GetItemInfo(id)) end,GetItemCooldown=function() return 0,0,1 end,
 PickupContainerItem=function(b,s) if CUR then BAG[s],CUR=CUR,nil else CUR,BAG[s]=BAG[s],nil CURS=s end end}
CursorHasItem=function() return CUR~=nil end ClearCursor=function() if CUR then BAG[CURS]=CUR CUR=nil end end GetCursorInfo=function() end DeleteCursorItem=function() CUR=nil end
PickupInventoryItem=function(s) local o=EQ[s] if CUR then EQ[s]=CUR CUR=o if o then BAG[CURS]=o CUR=nil end else CUR=o EQ[s]=nil end end
GetInventoryItemID=function(_,s) return EQ[s] end GetInventoryItemLink=function(_,s) return EQ[s] and select(2,GetItemInfo(EQ[s])) end
C_UnitAuras={GetAuraDataByIndex=function(u,i) return AURA[i] end,GetPlayerAuraBySpellID=function(id) for _,a in ipairs(AURA) do if a.spellId==id then return a end end end}
C_QuestLog={GetTitleForQuestID=function(id) if NOTITLE then return nil end return QN(id) end,IsQuestFlaggedCompleted=function(id) return DONE and DONE[id] or false end,IsOnQuest=function(id) return ONQ and ONQ[id] or false end,RequestLoadQuestByID=function() end,GetNumQuestLogEntries=function() return 0,0 end,GetLogIndexForQuestID=function(id) return ONQ and ONQ[id] and 1 or nil end,IsComplete=function() return false end,ReadyForTurnIn=function() return false end,GetQuestObjectives=function(id) return {{text=Q("目標進度","Objective").." 1/3",finished=false,numFulfilled=1,numRequired=3,type="monster"}} end,GetQuestType=function() return 81 end,GetInfo=function() end}
C_Map={GetBestMapForUnit=function() return MAP end,GetMapInfo=function(id) return {name=(id==MAP and ZONE) or Q("地圖","Map").." "..id,parentMapID=0,mapID=id,mapType=3} end,GetPlayerMapPosition=function() return {x=.5,y=.5,GetXY=function() return .5,.5 end} end,OpenWorldMap=function() end,GetMapChildrenInfo=function() return {} end,GetAreaInfo=function(id) return Q("地區","Area").." "..id end,SetUserWaypoint=function() end,CanSetUserWaypointOnMap=function() return true end,GetMapArtLayers=function() return {} end}
CreateVector2D=function(x,y) return {x=x,y=y} end UiMapPoint={CreateFromCoordinates=function(...) return {...} end}
ZONE="Z" MAP=1 GetZoneText=function() return ZONE end GetRealZoneText=GetZoneText
IsMounted=function() return MOUNT==true end IsResting=function() return false end GetMaxPlayerLevel=function() return 60 end LEVEL=55 UnitLevel=function() return LEVEL end
C_CurrencyInfo={GetCurrencyInfo=function(id) return {name=Q("真幣","Real"),quantity=5,maxQuantity=100,iconFileID=1,quality=1} end}
C_Reputation={GetFactionDataByID=function(id) return {reaction=REP or 5,name=Q("聲望","Faction"),currentStanding=100,factionID=id} end} C_ClassTalents={HasUnspentTalentPoints=function() if TAL then return true,TAL,0 end return false,0,0 end}
C_TooltipInfo={GetUnit=function() return nil end} C_Traits=nil UnitIsDeadOrGhost=function() return false end UnitIsPlayer=function() return false end
C_SpellBook={GetNumSpellBookSkillLines=function() return 0 end,IsSpellKnown=C_Spell.IsSpellKnown} C_TradeSkillUI={GetAllProfessionTradeSkillLines=function() return {} end}
GetNumSkillLines=function() return 0 end GetProfessions=function() end SOUNDKIT={} LE_PARTY_CATEGORY_HOME=1 GetNumGroupMembers=function() return 0 end IsInGroup=function() return false end IsInRaid=function() return false end
StaticPopup_Show=function(w,a,b,data) local d=StaticPopupDialogs[w] if d then RAWLOG("Popup",d.text and (a and string.format(d.text,a,b) or d.text)) RAWLOG("Popup",d.button1) RAWLOG("Popup",d.button2) end return {data=data} end StaticPopup_Hide=function() end
LEVEL_UP=1 GetQuestDifficultyColor=function() return {r=1,g=1,b=0} end IsMouseButtonDown=function() return false end GetPhysicalScreenSize=function() return 1920,1080 end

MT.CreateMaskTexture=function(self) return NEW("Texture",self) end MT.CreateLine=MT.CreateMaskTexture MT.CreateAnimationGroup=function(self) local g=NEW("Anim",self) g.CreateAnimation=function() return NEW("Anim",g) end return g end MT.GetPoint=function() return "CENTER",UIParent,"CENTER",0,0 end MT.GetVertexColor=function() return 1,1,1,1 end MT.GetTextColor=MT.GetVertexColor MT.GetTexCoord=function() return 0,0,0,1,1,0,1,1 end MT.GetCenter=function() return 1,1 end MT.GetNormalTexture=function(s) return NEW("Texture",s) end MT.GetPushedTexture=MT.GetNormalTexture MT.GetHighlightTexture=MT.GetNormalTexture MT.GetBackdropColor=MT.GetVertexColor MT.GetSize=function(s) return s:GetWidth(),s:GetHeight() end
for _,o in ipairs(OBJ) do for a,b in pairs(MT) do rawset(o,a,b) end end
UnitPosition=function() return 1,1,0,1 end WorldMapFrame.ScrollContainer=CreateFrame("Frame") WorldMapFrame.ScrollContainer.Child=CreateFrame("Frame") WorldMapFrame.GetMapID=function() return MAP end WorldMapFrame.__shown=false
