#!/usr/bin/env python3
"""Generate shared .pragma library MaterialIcons.js + lightweight MaterialIcon.qml (and apps/ copy)
plus tools/material_icons.js for Web Portal / Emulator."""
import json, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
icons = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "/tmp/ms/icons.json"))

FALLBACK = {
 "🏠":"home","💡":"lightbulb","📺":"tv","🧩":"apps","⚙️":"settings","🎵":"music","🧮":"calculate","📝":"notes",
 "⏱️":"timer","🌅":"fireplace","🔥":"fireplace","🕒":"schedule","🎯":"scoreboard","🎲":"casino","🌦️":"rainy",
 "🍅":"self_improvement","📏":"straighten","📊":"monitoring","🛋️":"weekend","🍽️":"dining","🍳":"kitchen",
 "🛏️":"bed","🚿":"shower","💻":"computer","🚪":"door","🌿":"yard","⛅":"partly_cloudy","☁️":"cloud","🌧️":"rainy",
 "☀️":"wb_sunny","🌙":"bedtime","🎬":"movie","🕯️":"relax","⛈️":"thunderstorm","❄️":"snowy","🌨️":"snowy","🌫️":"foggy",
 "🌤️":"partly_cloudy","🌥️":"partly_cloudy","🌩️":"thunderstorm","🔊":"volume_up","📶":"wifi",
}

qml_js = ".pragma library\n" + \
    "var PATHS = " + json.dumps(icons, separators=(",", ":")) + ";\n" + \
    "var EMOJI = " + json.dumps(FALLBACK, ensure_ascii=False, separators=(",", ":")) + ";\n" + \
"""var _URI_CACHE = {};
function svgUri(name, color) {
    var k = EMOJI[name] || (PATHS[name] ? name : "apps");
    var r = Math.round(color.r * 255), g = Math.round(color.g * 255), b = Math.round(color.b * 255);
    var a = Math.round(color.a * 100) / 100;
    var ck = k + "|" + r + "," + g + "," + b + "," + a;
    if (_URI_CACHE[ck]) return _URI_CACHE[ck];
    var d = PATHS[k] || PATHS["apps"];
    var uri = "data:image/svg+xml;utf8," + encodeURIComponent(
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 -960 960 960' fill='rgb(" +
        r + "," + g + "," + b + ")' fill-opacity='" + a + "'><path d='" + d + "'/></svg>"
    );
    _URI_CACHE[ck] = uri;
    return uri;
}
"""

qml = '''import QtQuick 2.15
import "MaterialIcons.js" as Icons

// Lightweight Material You vector icon — shares one .pragma library path table in RAM,
// rasterizes at native 1x size, cached & async for snappy Pi Zero W software rendering.
Item {
    id: iconRoot
    property string name: "apps"
    property int size: 22
    property color color: "#ffffff"

    implicitWidth: size
    implicitHeight: size
    width: size
    height: size

    Image {
        anchors.fill: parent
        sourceSize.width: iconRoot.size
        sourceSize.height: iconRoot.size
        cache: true
        asynchronous: true
        smooth: false
        source: Icons.svgUri(iconRoot.name, iconRoot.color)
    }
}
'''

for base in (ROOT/"src/yio_revival/ui", ROOT/"apps"):
    (base/"MaterialIcons.js").write_text(qml_js)
    (base/"MaterialIcon.qml").write_text(qml)

web_js = "const MI_PATHS=" + json.dumps(icons, separators=(",", ":")) + ";\nconst MI_EMOJI=" + json.dumps(FALLBACK, ensure_ascii=False, separators=(",", ":")) + ";\n" + \
"""function mi(name,size,color){size=size||20;const k=MI_EMOJI[name]||(MI_PATHS[name]?name:'apps');return '<svg class="mi" width="'+size+'" height="'+size+'" viewBox="0 -960 960 960" fill="'+(color||'currentColor')+'" style="vertical-align:middle;flex:none" aria-hidden="true"><path d="'+MI_PATHS[k]+'"/></svg>';}
"""
(ROOT/"tools/material_icons.js").write_text(web_js)
print("Generated lightweight MaterialIcon.qml + shared MaterialIcons.js")
