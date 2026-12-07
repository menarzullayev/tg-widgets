"""Browser preview of a widget with a stub TelegramWidget (from the widget docs,
"A first look in a browser"). A browser enforces none of the widget limits and
draws everything, so this checks layout and logic only, not the sandbox.

The stub answers request() with "ok" and applies the vote to its own state, so
the buttons can be tried by hand.
"""

from __future__ import annotations

import json
from pathlib import Path

STUB = """<!doctype html><meta charset="utf-8">
<style>:root{--tg-theme-bg-color:#182533;--tg-theme-text-color:#f5f5f5;--tg-theme-hint-color:#708499;
--tg-theme-link-color:#6ab3f3;--tg-theme-button-color:#5288c1;--tg-theme-button-text-color:#fff;
--tg-theme-secondary-bg-color:#232e3c;--tg-theme-destructive-text-color:#ec3942}
html{background:#0e1621}#bubble{width:340px;margin:24px auto;background:var(--tg-theme-bg-color);
color:var(--tg-theme-text-color);border-radius:14px;overflow:hidden}</style>
<script>
(function(){var h={},s=__STATE__;
function fire(t){(h[t]||[]).forEach(function(f){f.call(W)})}
var W=window.TelegramWidget={profile:1,isProfileAtLeast:function(n){return n<=1},colorScheme:'dark',
themeParams:{},isActive:true,isPreview:false,isForward:false,chatType:'private',
viewer:{id:1,first_name:'Test'},chatData:s.chatData,publicData:s.publicData,wallet:null,
HapticFeedback:{impactOccurred:function(){return this},notificationOccurred:function(){return this},selectionChanged:function(){return this}},
onEvent:function(t,f){(h[t]=h[t]||[]).push(f)},offEvent:function(){},ready:function(){window.__ready=true},
setResizeAnchor:function(){},watchPublicData:function(){window.__watching=true},unwatchPublicData:function(){},
openLink:console.log,openTelegramLink:console.log,copyText:console.log,
request:function(d){window.__requests=(window.__requests||[]).concat(d);
 return new Promise(function(ok){setTimeout(function(){var m=/^go:([01])$/.exec(d);
  if(m){var me=m[1]==='1',p=JSON.parse(W.publicData||'{"n":0}'),c=JSON.parse(W.chatData||'{}');
   if(c.me!==me){p.n+=me?1:(c.me===true?-1:0)}W.chatData=JSON.stringify({me:me});W.publicData=JSON.stringify(p);
   fire('chatDataChanged');fire('publicDataChanged')}
  var g=/^g:(\\d+):(\\d+)$/.exec(d);if(g){ok({result:JSON.stringify({ok:1,m:'Rahmat! +'+g[1]+' 🌿'})});return}
  ok({result:'ok'})},300)})}};
})();
</script><div id="bubble">"""


def build(
    widget: Path, out: Path, chat_data: str | None = None, public_data: str | None = '{"n":3}'
) -> Path:
    state = json.dumps({"chatData": chat_data, "publicData": public_data})
    html = STUB.replace("__STATE__", state) + widget.read_text("utf-8") + "</div>"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, "utf-8")
    return out
