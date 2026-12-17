import gi
gi.require_version("Pango", "1.0"); gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo
_L = Pango.Layout.new(PangoCairo.FontMap.get_default().create_context())
BAR_FONT = "Noto Sans, JetBrainsMono Nerd Font Propo 13px"     # style.css "*"
MEDIA_FONT = "Noto Sans, JetBrainsMono Nerd Font Propo Medium 12px"   # #custom-media
def px(text, font=BAR_FONT):
    _L.set_font_description(Pango.FontDescription.from_string(font))
    _L.set_text(text, -1)
    return _L.get_extents()[1].width / Pango.SCALE
