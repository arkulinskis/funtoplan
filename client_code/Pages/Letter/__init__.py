import anvil.js
import anvil.server
from anvil import *
from anvil.js import window

from ._anvil_designer import LetterTemplate
from ... import dom, ftp, pictures, state
from ...dom import h

KINDS = [("event", "Event"), ("task", "Job"), ("bring", "Bring along")]


class Letter(LetterTemplate):
    """The school letter (#letter). A photo is read on this device (theme/assets/ftp-letter.js, English and French) or
    the text of an email is pasted; nothing leaves the browser. Every date, form and thing to bring comes back as a
    suggestion with the line of the letter beside it. Missing years, 03/04 and bare weekdays are asked about, and nothing
    is on the board until a grown-up presses the button. The photo is thrown away unless they tick "keep"."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.d = ftp.loose(self.dom_nodes)
        self.photo = ftp.loose(None)
        self.text = ""
        self.rows: list = []
        self.sure = 100
        self.year = ftp.loose(None)
        self.order = ftp.loose(None)
        self.has_year = self.has_order = False
        self.for_kid = ""
        ftp.follow(self)
        self.add_event_handler("hide", self._bye)
        self._ask()
        self.refresh()

    def _bye(self, **event_args):
        letter = getattr(window, "FTPLetter", None)
        if letter:
            letter.stop()

    def refresh(self):
        x = ftp.x()
        if not x.get("ready"):
            dom.fill(self.d["ask"], ftp.not_ready())
            return
        rows = []
        for p in x["photos"]:
            it = ftp.item_by_id(p["item"])
            rows.append(h("div", "hm-row", h("div", "sp", h("b", None, it["title"] if it else "A letter"),
                          h("div", "small muted", "Kept until %s" % ftp.day_text(p["until"], True))),
                          dom.btn("Look", lambda p=p: self._look(p), "btn btn-sm"),
                          h("button", "icon-btn", dom.ic("trash"), aria_label="Delete this photo", on=lambda p=p: ftp.do("photo_delete", {"id": p["id"]}, "Photo deleted"))))
        dom.fill(self.d["kept"], [h("h2", "section-title", "Letters you kept"), h("div", "neu hm-list", rows)] if rows else None)

    def _look(self, p):
        m = anvil.server.call("ftp_photo", p["id"])
        if isinstance(m, dict):
            state.toast("That photo isn't there any more.")
            return
        anvil.alert(Image(source=m, height="520", display_mode="shrink_to_fit"), buttons=[("Close", None)], large=True)

    # ---- 1 photo or text
    def _ask(self, note=None):
        pick = h("input", "ui-sr", type="file", accept="image/*", id="hm-file", aria_label="Photo of the letter")
        pick.addEventListener("change", anvil.js.report_exceptions(lambda e: self._read(pick.files[0]) if pick.files.length else None))
        self.paste = dom.inp("textarea", self.text, rows="5", placeholder="Or paste the text of the school's email here", aria_label="Text of the letter")
        dom.fill(self.d["ask"], note, h("div", "neu hm-letter", h("label", "hm-shoot", h("span", "hm-shoot-ic", "📷", aria_hidden="true"), h("b", None, "Take or choose a photo"),
                 h("span", "small", "It is read on this device and goes nowhere."), pick),
                 h("div", "hm-form", self.paste, dom.btn("Read this text", self._from_text, "btn btn-dark", "arrow"))))

    def _from_text(self):
        self.text = dom.val(self.paste)
        if not self.text:
            self.paste.focus()
            return
        self._engine()
        self.sure, self.photo = 100, None
        self._parse()

    def _engine(self):
        """theme/assets/ftp-letter.js; it fetches the 8 MB reader itself, on the first photo."""
        return window.FTPLetter

    def _read(self, blob):
        words = {"load": "Getting the reader ready (about 8 MB, the first time only)", "read": "Reading the letter", "turn": "Turning it round and trying again"}
        line, bar = h("b", None, words["load"]), h("i")
        dom.fill(self.d["review"], None)
        dom.fill(self.d["ask"], h("div", "neu hm-form hm-reading", line, h("div", "bar", bar), h("p", "small muted", "This happens on your device. It can take half a minute on an older phone.")))

        def step(name, part=None):
            ftp.text(line, words.get(str(name), "Reading the letter"))
            bar.style.width = "%d%%" % int((part or 0) * 100)
        try:
            r = self._engine().read(blob, step)
        except Exception as e:
            print("letter:", e)
            self._ask(h("div", "notice", "This photo couldn't be read. Try again with more light and the letter flat, as a JPG or PNG, or paste the text instead."))
            return
        self.photo, self.text, self.sure = blob, str(r.text), int(r.sure)
        self._ask()
        self._parse()

    # ---- 2 look at what was found
    def _parse(self):
        res = window.FTPLetter.parse(self.text, ftp.today_str())
        res = ftp.loose(window.JSON.parse(window.JSON.stringify(res)))
        self.year = self.order = None
        self.has_year, self.has_order = bool(res["asks"]["year"]), bool(res["asks"]["order"])
        self.rows = []
        for i in res["items"]:
            d = i["date"]
            self.rows.append({"on": True, "kind": i["kind"], "title": i["title"], "line": i["line"], "time": i["time"] or "", "who": self.for_kid,
                              "day": d["options"][0] if d and not d["ask"] else "", "ask": d["ask"] if d else None, "options": list(d["options"]) if d else [],
                              "noyear": bool(d and (getattr(d, "noyear", None) or d["ask"] == "year")), "warn": bool(d and getattr(d, "warn", None)),
                              "fits": getattr(d, "fits", None) if d else None})
        self._draw()
        self.d["review"].scrollIntoView({"block": "start"})

    def _settle(self):
        """Dates that hang on the two questions at the top get their day once they are answered."""
        for r in self.rows:
            if r["ask"] == "order" and self.order is not None and (self.year or not r["noyear"]):
                r["day"] = r["options"][self.order]
                if self.year and r["noyear"]:
                    r["day"] = str(self.year) + r["day"][4:]
            elif r["ask"] == "year" and self.year:
                r["day"] = str(self.year) + r["options"][0][4:]

    def _answer(self, what, value):
        self._keep()
        setattr(self, what, value)
        self._settle()
        self._draw()

    def _draw(self):
        rows = self.rows
        if not rows:
            dom.fill(self.d["review"], dom.empty("🔎", "No dates, forms or things to bring found."), self._raw(True))
            return
        top = []
        if self.sure < 90:  # measured: clean photos 94 and up, a lamp shadow 85, handwriting-like type under 80
            top.append(h("div", "notice", "This photo was hard to read. Check every line against the paper, or try again with more light and the letter flat."))
        if self.has_year:
            years = sorted(set(o[:4] for r in rows if r["noyear"] for o in r["options"]))
            fits = [r["fits"][:4] for r in rows if r["fits"]]
            hint = " The weekdays in the letter fit %s." % fits[0] if fits and len(set(fits)) == 1 else ""
            top.append(h("div", "hm-q", h("b", None, "The letter doesn't say which year. Which one is it?" + hint),
                         dom.chips([(y, y) for y in years], self.year, lambda k: self._answer("year", k), "Year")))
        if self.has_order:
            r = next(x for x in rows if x["ask"] == "order")
            top.append(h("div", "hm-q", h("b", None, "A date like %s/%s can be read two ways. Which is right?" % (r["options"][0][8:], r["options"][0][5:7])),
                         dom.chips([(i, "%d %s" % (int(o[8:]), ftp.MON[int(o[5:7]) - 1])) for i, o in enumerate(r["options"][:2])], self.order, lambda k: self._answer("order", k), "Day first or month first")))
        people = [("", "Everyone")] + [(m["id"], m["name"]) for m in ftp.active_members()]
        if ftp.kids():
            who = dom.select(people, self.for_kid, aria_label="Whose letter is it?")
            who.addEventListener("change", lambda e: self._whose(dom.val(who)))
            top.append(h("div", "hm-q row wrap", h("b", None, "Whose letter is it?"), who))
        cards = [self._card(i, r, people) for i, r in enumerate(rows)]
        n = len([r for r in rows if r["on"]])
        keep = None
        self.keep_box = ftp.loose(None)
        if self.photo is not None:
            lab, self.keep_box = dom.tick("Keep a small copy of the photo with the first card (%s, deleted after %d days)"
                                          % ("only you see it" if ftp.x()["photos_who"] == "me" else "all grown-ups here see it", ftp.x()["keep"]["photos"]), False)
            keep = lab
        self.add_btn = dom.btn("Put %d on the fridge" % n, self._save, "btn btn-dark btn-lg", "check")
        dom.fill(self.d["review"], h("h2", "section-title", "Found in the letter"), h("p", "small muted", "Suggestions only, nothing is on the board yet. Check each date against its line, and look for anything missing."),
                 top, h("div", "hm-found", cards), keep, h("div", "row wrap", self.add_btn), self._raw(False))

    def _raw(self, opened):
        return h("details", "hm-raw", h("summary", None, "The text as it was read"), h("pre", None, self.text), open=opened)

    def _card(self, i, r, people):
        lab, box = dom.tick("Add this", r["on"])
        box.addEventListener("change", lambda e: self._count())
        r["f_on"] = box
        r["f_kind"] = dom.select(KINDS, r["kind"], aria_label="What is it")
        r["f_title"] = dom.inp(value=r["title"], maxlength="140", aria_label="Title")
        r["f_day"] = dom.inp("date", r["day"], aria_label="Date")
        r["f_time"] = dom.inp("time", r["time"], aria_label="Time")
        r["f_who"] = dom.select(people, r["who"], aria_label="For whom")
        ask = None
        if r["ask"] == "weekday" and not r["day"]:
            ask = h("div", "hm-q s", "Only a weekday is given. Which one?", dom.chips([(o, ftp.day_text(o, True)) for o in r["options"]], "", lambda k: self._pick_day(i, k), "Which day"))
        elif r["ask"] and not r["day"]:
            ask = h("div", "small b hm-warn", "Answer the question above, or pick the date yourself.")
        elif r["warn"]:
            ask = h("div", "small b hm-warn", "The weekday and the date in the letter don't match. Check the paper.")
        return h("article", "hm-find k-" + r["kind"], h("div", "row", lab, h("span", "sp"), r["f_kind"]), r["f_title"], ask,
                 h("div", "hm-find-when", r["f_day"], r["f_time"], r["f_who"]), h("p", "hm-source", h("span", "small", "In the letter: "), "“%s”" % r["line"]))

    def _keep(self):
        for r in self.rows:
            if "f_on" in r:
                r.update(on=bool(r["f_on"].checked), kind=dom.val(r["f_kind"]), title=dom.val(r["f_title"]), day=dom.val(r["f_day"]), time=dom.val(r["f_time"]), who=dom.val(r["f_who"]))

    def _count(self):
        n = len([r for r in self.rows if r["f_on"].checked])
        self.add_btn.lastChild.textContent = "Put %d on the fridge" % n

    def _whose(self, kid):
        self._keep()
        self.for_kid = kid
        for r in self.rows:
            r["who"] = kid
        self._draw()

    def _pick_day(self, i, day):
        self._keep()
        self.rows[i]["day"] = day
        self._draw()

    # ---- 3 onto the board
    def _save(self):
        self._keep()
        out = []
        for r in self.rows:
            if not r["on"]:
                continue
            missing = None
            if not r["title"]:
                missing = ("f_title", "Give it a title, or untick it.")
            elif r["kind"] != "task" and not r["day"]:
                missing = ("f_day", "“%s” still needs a date." % r["title"][:40])
            elif r["kind"] == "event" and not r["time"]:
                missing = ("f_time", "What time is “%s”? The letter doesn't say." % r["title"][:40])
            if missing:
                state.toast(missing[1], "error")
                r[missing[0]].focus()
                return
            x = {"kind": r["kind"], "title": r["title"], "day": r["day"] or None, "member": r["who"] or None}
            if r["kind"] == "event":
                y, mo, dd = [int(v) for v in r["day"].split("-")]
                hh, mm = [int(v) for v in r["time"].split(":")[:2]]
                x["event_at"] = ftp.jsdate(y, mo - 1, dd, hh, mm).toISOString()
            if r["kind"] == "bring":
                x["pic"] = pictures.guess(r["title"], "🎒")
            out.append(x)
        if not out:
            state.toast("Tick at least one line first.")
            return
        keep = self.keep_box is not None and bool(self.keep_box.checked)
        d = ftp.run("letter_add", {"items": out})
        if not d:
            return
        if keep and self.photo is not None:
            first = next((m["id"] for m in d["made"] if m["kind"] != "bring"), None)
            media = anvil.js.to_media(window.FTPLetter.small(self.photo))
            r = state.call("ftp_photo_add", media, first, self.for_kid or None)
            if r:
                ftp.run("bootstrap")
        n = len(out)
        self.rows, self.photo, self.text = [], None, ""
        self._ask(h("div", "hm-ok", h("b", None, "%s on the fridge." % ftp.plural(n, "thing")), h("a", "btn btn-sm", "See the week", href="#week"), h("a", "btn btn-sm", "Door list", href="#leave")))
        dom.fill(self.d["review"], None)
        window.scrollTo(0, 0)
