"""Emergency numbers for the babysitter page, each with the official page it was read from (checked 26 Dec 2026).
Numbers change rarely, but they do: check them again once a year, and never add one without its source."""
CHECKED = "December 2026"
# code: (name, [(what, number, when)], [(source name, url)])
LINES = {
    "CA": ("Canada", [("Police, fire, ambulance", "911", ""), ("Poison centre", "1-844-764-7669", "in Québec: 1-800-463-5060")], [("infopoison.ca", "https://infopoison.ca/")]),
    "US": ("United States", [("Police, fire, ambulance", "911", ""), ("Poison Help", "1-800-222-1222", "")], [("medlineplus.gov", "https://medlineplus.gov/ency/article/001927.htm"), ("poison help", "https://medlineplus.gov/poisoning.html")]),
    "GB": ("United Kingdom", [("Police, fire, ambulance", "999", "112 works too"), ("Medical advice", "111", "not life-threatening")], [("nhs.uk", "https://www.nhs.uk/nhs-services/urgent-and-emergency-care-services/when-to-call-999/")]),
    "IE": ("Ireland", [("Police, fire, ambulance", "112", "999 works too"), ("Poisons line", "01 809 2166", "8 am to 10 pm")], [("poisons.ie", "https://www.poisons.ie/")]),
    "FR": ("France", [("All emergencies", "112", ""), ("Ambulance (SAMU)", "15", ""), ("Police", "17", ""), ("Fire", "18", ""), ("By text message", "114", "deaf or hard of hearing")], [("service-public.gouv.fr", "https://www.service-public.gouv.fr/particuliers/vosdroits/F33954")]),
    "DE": ("Germany", [("Fire, ambulance", "112", ""), ("Doctor on call", "116117", "not life-threatening")], [("gesund.bund.de", "https://gesund.bund.de/en/notfallnummern")]),
    "LV": ("Latvia", [("All emergencies", "112", "")], [("vugd.gov.lv", "https://www.vugd.gov.lv/en")]),
    "CH": ("Switzerland", [("All emergencies", "112", ""), ("Poison centre", "145", "")], [("toxinfo.ch", "https://www.toxinfo.ch/")]),
    "AU": ("Australia", [("Police, fire, ambulance", "000", ""), ("Poisons line", "13 11 26", "")], [("healthdirect.gov.au", "https://www.healthdirect.gov.au/poisoning")]),
    "NZ": ("New Zealand", [("Police, fire, ambulance", "111", ""), ("Poisons centre", "0800 764 766", "")], [("police.govt.nz", "https://www.police.govt.nz/contact-us/calling-emergency-111"), ("poisons.co.nz", "https://poisons.co.nz/")]),
    "EU": ("Another EU country", [("All emergencies", "112", "")], [("digital-strategy.ec.europa.eu", "https://digital-strategy.ec.europa.eu/en/policies/112")]),
}
ORDER = ["CA", "US", "GB", "IE", "FR", "DE", "LV", "CH", "AU", "NZ", "EU"]
