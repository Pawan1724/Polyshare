"""Name pools for the synthetic data.

Four pools are kept apart on purpose:
  * IN_* / W_*      -> people on the synthetic "client entity list"
  * OUTSIDER_*      -> people who appear in documents but are NOT on the list
                       (only Presidio/spaCy can catch them: tests residual recall)
  * FAKE_*          -> pseudonyms written into the output
Because the pools are disjoint, a leak check can scan the output for any
source name and know that every hit is a real leak, never a pseudonym.
"""

IN_FIRST = ["Rahul", "Priya", "Venkatesh", "Lakshmi", "Srinivas", "Ananya", "Arjun",
            "Kavya", "Mohammed", "Fatima", "Sandeep", "Deepika", "Harpreet", "Gurpreet",
            "Aditya", "Sneha", "Karthik", "Divya", "Ramesh", "Sunita", "Abhishek",
            "Pooja", "Vikram", "Meera", "Suresh", "Nandini", "Rohan", "Ishaan", "Tanvi",
            "Siddharth"]
IN_LAST = ["Sharma", "Iyer", "Reddy", "Patel", "Nair", "Gupta", "Khan", "Singh",
           "Mukherjee", "Chatterjee", "Rao", "Menon", "Joshi", "Desai", "Kulkarni",
           "Pillai", "Banerjee", "Agarwal", "Verma", "Choudhary", "Naidu", "Hegde",
           "Bhat", "Saxena", "Malhotra"]
W_FIRST = ["Robert", "William", "Jennifer", "Elizabeth", "Michael", "Katherine",
           "Christopher", "Daniel", "Margaret", "Jonathan", "Alexander", "Victoria",
           "Benjamin", "Samantha", "Patrick"]
W_LAST = ["Thompson", "Whitaker", "Kowalski", "Fitzgerald", "Nakamura", "Okafor",
          "Henderson", "Lindqvist", "Gallagher", "Moreno", "Brennan", "Castillo",
          "Hughes", "Sullivan", "Hartmann"]

NICKNAMES = {
    "Robert": ["Bob", "Rob", "Bobby"], "William": ["Will", "Bill", "Billy"],
    "Jennifer": ["Jen", "Jenny"], "Elizabeth": ["Liz", "Beth", "Lizzie"],
    "Michael": ["Mike", "Mikey"], "Katherine": ["Kate", "Katie", "Kathy"],
    "Christopher": ["Chris"], "Daniel": ["Dan", "Danny"], "Margaret": ["Maggie", "Peggy"],
    "Jonathan": ["Jon", "Jonny"], "Alexander": ["Alex", "Sasha"],
    "Victoria": ["Vicky", "Tori"], "Benjamin": ["Ben"], "Samantha": ["Sam"],
    "Patrick": ["Pat"], "Venkatesh": ["Venky", "Venkat"], "Lakshmi": ["Laxmi"],
    "Srinivas": ["Srini", "Cheenu"], "Mohammed": ["Mohd", "Md"], "Abhishek": ["Abhi"],
    "Aditya": ["Adi"], "Karthik": ["Karthi"], "Siddharth": ["Sid"], "Vikram": ["Vicky"],
    "Deepika": ["Deepu"], "Priya": ["Pri"],
}

# Short or common names. Alone they are matched only when Capitalised.
AMBIGUOUS = {"will", "bill", "bob", "rob", "pat", "sam", "jon", "dan", "may", "mark",
             "sid", "adi", "ben", "chris", "kate", "liz", "md", "mohd", "pri", "vicky",
             "deepu", "abhi", "srini", "alex", "jen", "mike", "beth", "tori", "khan",
             "singh", "bhat", "rao", "nair", "iyer", "billy", "bobby", "danny", "katie"}

# Names that are also everyday English words: besides Capitalised, they must
# not open a sentence ("Will you send...", "Mark this done", "May 2026").
ENGLISH_WORDS = {"will", "bill", "rob", "pat", "may", "mark", "max", "ray", "rose", "grace",
                 "sunny", "md", "sue", "art", "jack", "frank", "hope", "joy", "dawn", "lily"}

# Words spaCy sm tends to tag as PERSON in exports: field labels and
# common chat words. Used to drop NER false positives, never list hits.
NER_STOPWORDS = {"aadhaar", "aadhar", "pan", "mobile", "owner", "contact", "customer", "notes",
                 "event", "organizer", "location", "path", "attendees", "action", "regards",
                 "thanks", "thx", "hi", "hey", "dear", "team", "subject", "from", "to", "cc",
                 "bhai", "pls", "fwd", "re", "invoice", "ticket", "lead", "company"} | ENGLISH_WORDS

ORGS = [
    ("Brightwater Logistics", "BWL", "brightwater-logistics.com"),
    ("Kestrel Analytics", "KSA", "kestrelanalytics.io"),
    ("Sahyadri Agro Exports", "SAE", "sahyadri-agro.in"),
    ("Nilgiri Fintech", "NFT", "nilgirifintech.com"),
    ("Ironbridge Capital", "IBC", "ironbridgecap.com"),
    ("Tarang Media Works", "TMW", "tarangmedia.in"),
    ("Bluefin Health Systems", "BHS", "bluefinhealth.com"),
    ("Deccan Textile Mills", "DTM", "deccantextile.co.in"),
]

OUTSIDER_FIRST = ["Farhan", "Neha", "Oliver", "Ritu", "Gaurav", "Shalini", "Thomas",
                  "Anjali", "Manish", "Rebecca", "Imran", "Swati", "George", "Pallavi"]
OUTSIDER_LAST = ["Qureshi", "Kapoor", "Grant", "Bansal", "Mehta", "Trivedi", "Walsh",
                 "Bhatia", "Sinha", "Carter", "Ansari", "Dubey", "Morrison", "Jain"]

FAKE_FIRST = ["Arlo", "Bina", "Cyrus", "Dalia", "Esha", "Felix", "Gita", "Hugo", "Ines",
              "Jai", "Kiara", "Leon", "Mira", "Nikhil", "Opal", "Parth", "Quinn", "Rhea",
              "Soren", "Tara", "Uma", "Vihaan", "Wren", "Yash", "Zara", "Amara", "Bodhi",
              "Celia", "Devan", "Elsa", "Faye", "Gideon", "Hana", "Ivo", "Juno", "Kabir",
              "Lena", "Milo", "Nora", "Omar"]
FAKE_LAST = ["Ashworth", "Bellamy", "Corwin", "Dhillon", "Ellery", "Fairbanks", "Garewal",
             "Holloway", "Ingram", "Jarrell", "Kendrick", "Lowell", "Mahajan", "Northcott",
             "Ormsby", "Prescott", "Quayle", "Ramsden", "Sethi", "Talwar", "Underhill",
             "Vance", "Wadhwa", "Yardley", "Zubair", "Arora", "Bajwa", "Calloway",
             "Dunmore", "Everly", "Fenwick", "Grover", "Hastings", "Ivers", "Juneja",
             "Kingsley", "Lambert", "Mansell", "Nayyar", "Oberoi"]
FAKE_ORG_A = ["Aster", "Birchline", "Cobalt", "Driftwood", "Ember", "Foxglove", "Granite",
              "Harbor", "Indigo", "Juniper", "Kingfisher", "Lumen", "Meridian", "Northwind"]
FAKE_ORG_B = ["Partners", "Holdings", "Systems", "Labs", "Traders", "Works", "Group",
              "Solutions", "Ventures", "Industries"]

# One-step transliteration swaps common in romanised Indian names.
TRANSLIT = [("ksh", "x"), ("x", "ksh"), ("ee", "i"), ("oo", "u"), ("w", "v"), ("v", "w"),
            ("sh", "s"), ("th", "t"), ("aa", "a"), ("ph", "f"), ("mm", "m"),
            ("ohammed", "uhammad"), ("srini", "shrini"), ("ya", "ia")]


def _check_disjoint():
    src = {n.lower() for n in IN_FIRST + IN_LAST + W_FIRST + W_LAST}
    for pool in (OUTSIDER_FIRST + OUTSIDER_LAST, FAKE_FIRST + FAKE_LAST):
        clash = src & {n.lower() for n in pool}
        assert not clash, f"name pools overlap: {clash}"


_check_disjoint()
