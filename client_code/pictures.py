"""A picture for a job or a thing to bring, guessed from its words (English and French). Grown-ups can pick another one."""
import re

WORDS = [("teeth|tooth|dent", "🪥"), ("swim|piscine|natation|bath|bain|shower|douche", "🏊"), ("dog|chien|walk the", "🐶"), ("cat|chat|litter|litiere", "🐱"),
         ("fish|poisson", "🐠"), ("bed|lit|pyjama|pajama", "🛏️"), ("dish|vaisselle|plate|table|assiette", "🍽️"), ("recycl", "♻️"),
         ("trash|garbage|bin|poubelle|rubbish", "🗑️"), ("toy|jouet|tidy|clean|range|menage|room|chambre", "🧸"), ("lunch|boite a|snack|collation|gouter", "🍱"),
         ("water|eau|gourde|bottle", "💧"), ("plant|garden|jardin|flower|fleur", "🪴"), ("homework|devoir|read|lire|book|livre|library|biblio", "📚"),
         ("bag|sac|backpack", "🎒"), ("shoe|chaussure|soulier|sneaker|basket", "👟"), ("boot|botte", "🥾"), ("glove|mitten|mitaine|gant", "🧤"),
         ("scarf|foulard", "🧣"), ("hat|chapeau|tuque|bonnet|casquette|cap\\b", "🧢"), ("rain|pluie|umbrella|parapluie", "☔"),
         ("coat|jacket|manteau|veste", "🧥"), ("wash|laundry|lavage|linge|cloth|vetement|socks|chaussette", "🧺"), ("car\\b|voiture|auto\\b", "🚗"),
         ("bike|velo", "🚲"), ("piano|music|musique|guitar|violin", "🎵"), ("ball|soccer|foot|sport|gym|hockey", "⚽"), ("skat|patin", "⛸️"),
         ("paint|draw|art|dessin|bricolage", "🎨"), ("cook|cuisin|dinner|souper|diner|breakfast|dejeuner", "🍳"), ("form|sign|letter|lettre|paper|papier|money|argent", "✉️"),
         ("medic|pill|inhaler", "💊"), ("gift|cadeau|birthday|anniversaire", "🎁"), ("phone|call|appel", "📞"), ("milk|lait", "🥛"), ("snow|neige|pelle", "⛄")]
CHOICES = ["🪥", "🛏️", "🧸", "🍽️", "🎒", "🏊", "👟", "🧥", "🧢", "🧤", "☔", "🍱", "💧", "📚", "✉️", "⚽", "🎵", "🎨", "🐶", "🐱", "🪴", "♻️", "🗑️", "🧺", "🚲", "⭐"]


def guess(title, fallback="⭐"):
    t = (title or "").lower()
    for a, b in (("é", "e"), ("è", "e"), ("ê", "e"), ("î", "i"), ("à", "a"), ("â", "a"), ("ç", "c")):
        t = t.replace(a, b)
    for words, pic in WORDS:
        if re.search("(?:^|[^a-z])(?:%s)" % words, t):
            return pic
    return fallback
