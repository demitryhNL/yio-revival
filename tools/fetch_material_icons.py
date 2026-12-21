import urllib.request, re, json, concurrent.futures as cf
M = {
"home":"home","lightbulb":"lightbulb","tv":"tv","apps":"apps","settings":"settings","music":"music_note",
"calculate":"calculate","notes":"sticky_note_2","timer":"timer","fireplace":"fireplace","schedule":"schedule",
"scoreboard":"scoreboard","casino":"casino","weather":"partly_cloudy_day","self_improvement":"self_improvement",
"straighten":"straighten","monitoring":"monitoring","wifi":"wifi","speaker":"speaker","movie":"movie",
"wb_sunny":"sunny","bedtime":"bedtime","power":"power_settings_new","power_off":"power_off","cloud":"cloud",
"refresh":"refresh","play":"play_arrow","pause":"pause","stop":"stop","skip_next":"skip_next",
"skip_previous":"skip_previous","volume_up":"volume_up","volume_down":"volume_down","volume_off":"volume_off",
"keyboard":"keyboard","keyboard_hide":"keyboard_hide","expand_more":"keyboard_arrow_down","backspace":"backspace",
"shift":"arrow_upward","enter":"keyboard_return","weekend":"weekend","dining":"dining","kitchen":"kitchen",
"bed":"bed","shower":"shower","computer":"computer","door":"door_front","yard":"yard","person":"account_circle",
"bolt":"bolt","water_drop":"water_drop","air":"air","close":"close","check":"check","check_box":"check_box",
"check_box_blank":"check_box_outline_blank","tune":"tune","palette":"palette","gamepad":"sports_esports",
"touch":"touch_app","build":"build","save":"save","upload":"upload","download":"download","search":"search",
"battery":"battery_full","vibration":"vibration","delete":"delete","add":"add","swap":"swap_horiz",
"visibility":"visibility","visibility_off":"visibility_off","restart":"restart_alt","router":"router","lock":"lock",
"dashboard":"dashboard","relax":"wb_twilight","light_mode":"light_mode","dark_mode":"dark_mode","rainy":"rainy",
"thunderstorm":"thunderstorm","snowy":"weather_snowy","foggy":"foggy","partly_cloudy":"partly_cloudy_day",
"cast":"cast","edit":"edit","arrow_up":"arrow_upward","arrow_down":"arrow_downward","memory":"memory",
"restaurant":"restaurant","coin":"paid","pizza":"local_pizza","star":"star","sd":"sd_card","info":"info",
"history":"history","queue_music":"queue_music","album":"album","headphones":"headphones",
"arrow_forward":"arrow_forward","brightness":"brightness_medium","timer_off":"timer_off","hourglass":"hourglass_empty",
"notifications":"notifications","logout":"logout","login":"login","key":"key","link":"link","emoji_events":"emoji_events",
}
def get(item):
    k,n = item
    u=f"https://cdn.jsdelivr.net/npm/@material-symbols/svg-400/rounded/{n}-fill.svg"
    try:
        s=urllib.request.urlopen(u,timeout=20).read().decode()
        d=re.findall(r'<path d="([^"]+)"',s)
        return k,("".join(d) if d else None)
    except Exception as e:
        return k,None
out={}
with cf.ThreadPoolExecutor(12) as ex:
    for k,d in ex.map(get,M.items()):
        if d: out[k]=d
        else: print("MISSING",k,M[k])
json.dump(out,open("/tmp/ms/icons.json","w"),separators=(",",":"))
print(len(out),"icons", sum(len(v) for v in out.values()),"bytes")
