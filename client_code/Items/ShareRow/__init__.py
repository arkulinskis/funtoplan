from anvil import *

from ._anvil_designer import ShareRowTemplate
from ... import dom, ftp
from ...dom import h


class ShareRow(ShareRowTemplate):
    """One kind of work in "The work behind the family" on the Family page: what it is, and how often each grown-up did it
    in the last 30 days, in the order they joined. No bars, no percentages, no first place.
    item = {"title", "sub", "pairs": [(member, count)]} from Pages/Family."""

    def __init__(self, **properties):
        super().__init__(**properties)
        d = ftp.loose(self.dom_nodes)
        ftp.text(d["title"], self.item["title"])
        ftp.text(d["sub"], self.item["sub"])
        dom.fill(d["who"], [h("span", "hm-sharewho", dom.face(m, "xs"), h("b", None, str(n)), h("span", "ui-sr", " " + m["name"])) for m, n in self.item["pairs"]])
