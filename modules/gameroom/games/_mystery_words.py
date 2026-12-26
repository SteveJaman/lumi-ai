"""The stories for mystery.py: places, people, deeds and the sentences they're told in. Nothing here decides anything."""

# id, title, how the party is stuck there, places (name, what it's like), roles, deeds
# a deed: what happened (told at the start), where?, how?, the things it could have been done with, how the end is told
SETTINGS = {
    "train": {
        "title": "the night train to Varn", "stuck": "The train stands in the snow until morning, and nobody can get off.", "limit": "before the snow plough comes",
        "places": [("the dining car", "The lamps swing a little and the cutlery hums."), ("the galley", "It smells of burnt sugar and strong soap."), ("the luggage van", "Trunks creak against their straps."),
                   ("the sleeping car", "Behind one curtain somebody snores in three-four time."), ("the observation lounge", "Snow slides down the great curved window."),
                   ("the mail van", "Letters stand in their racks like a silent audience."), ("the smoking room", "The leather chairs have kept the shape of last night's guests.")],
        "roles": ["the conductor", "a touring pianist", "the head cook", "a stamp dealer", "a retired admiral", "a travelling baker", "a crossword champion", "the sleeping-car steward", "a hat maker", "a railway inspector"],
        "deeds": [
            {"title": "The vanished cake recipe", "what": "The secret recipe for the seven-layer Varn cake travelled in a locked tin. This morning the empty tin lay beside the tracks. Somebody opened it on board during the night.",
             "where": "Where was the tin opened?", "how": "What was it opened with?", "did": "opened the recipe tin", "things": ["the oyster knife", "the hairpin", "the ice pick", "the letter opener", "the corkscrew", "the ticket punch"]},
            {"title": "The silent canary", "what": "The company's clockwork canary has sung at every departure for eighty years. Tonight it was carried off, jammed, and put back on its perch without a sound.",
             "where": "Where was the canary jammed?", "how": "What was it jammed with?", "did": "jammed the clockwork canary", "things": ["the toffee", "the candle wax", "the champagne cork", "the knitting wool", "the chewing gum", "the hat pin"]},
            {"title": "The missing page", "what": "One page has been taken out of the passenger ledger, very neatly. The ledger was back in its drawer at breakfast, but it had been on a journey of its own.",
             "where": "Where was the page taken out?", "how": "What was it taken out with?", "did": "removed the page from the ledger", "things": ["the razor", "the embroidery scissors", "the cheese wire", "the paper knife", "the wet string", "the cigar cutter"]}]},
    "hotel": {
        "title": "the Hotel Meerblick, by the sea", "stuck": "The tide has covered the causeway, and nobody leaves before it falls.", "limit": "before the tide falls",
        "places": [("the winter garden", "Palms drip on the tiles."), ("the ballroom", "One forgotten balloon wanders across the floor."), ("the wine cellar", "It's cool, and every step has an echo."),
                   ("the library", "Somebody has put the atlases back upside down."), ("the roof terrace", "The flags snap in the wind."), ("the laundry", "Steam hangs over the sheets."), ("the boathouse", "Water slaps under the planks.")],
        "roles": ["the night porter", "an opera singer", "the hotel's owner", "a shell collector", "a swimming teacher", "a card magician", "the wine steward", "a travel writer", "a retired judge", "the bandleader"],
        "deeds": [
            {"title": "The plaster pearl", "what": "The Great Pearl of Meerblick, pride of the house, turned out to be painted plaster when the mayor tapped it at breakfast. The glass case had been opened in the night and closed again.",
             "where": "Where was the case opened?", "how": "What was it opened with?", "did": "swapped the pearl", "things": ["the nail file", "the tuning fork", "the fish knife", "the cake server", "the shoehorn", "the umbrella"]},
            {"title": "The trumpet that wouldn't", "what": "At the gala the famous silver trumpet gave one sad bubble and no more. Somebody had taken it from its stand, stopped it up, and returned it polished.",
             "where": "Where was the trumpet stopped up?", "how": "What was it stopped up with?", "did": "stopped up the silver trumpet", "things": ["the marzipan", "the bath sponge", "the napkin", "the seaweed", "the mashed potato", "the rubber duck"]},
            {"title": "The rewritten prize list", "what": "The sandcastle prize went to a castle that nobody built. The sealed list of winners had been opened, changed and sealed again overnight.",
             "where": "Where was the list changed?", "how": "What was the seal lifted with?", "did": "changed the prize list", "things": ["the hot spoon", "the curling iron", "the palette knife", "the teapot", "the violin string", "the butter knife"]}]},
    "observatory": {
        "title": "the observatory on Mount Orla", "stuck": "The cable car doesn't run in this wind, so everybody stays on the summit.", "limit": "before the cable car runs again",
        "places": [("the dome", "The great telescope looks at a closed roof."), ("the map room", "Paper planets turn on their threads."), ("the darkroom", "A red lamp makes everybody look guilty."),
                   ("the canteen", "Somebody has built a small Saturn out of doughnuts."), ("the clock room", "Eleven clocks tick, not quite together."), ("the workshop", "Curls of brass crunch underfoot."), ("the balcony", "Frost flowers grow on the railing.")],
        "roles": ["the head astronomer", "a comet hunter", "the lens grinder", "a visiting poet", "the cook", "a science reporter", "the night assistant", "a clock maker", "a map maker", "the cable car driver"],
        "deeds": [
            {"title": "The comet that was jam", "what": "The new comet, already announced to the press, was a smear of raspberry jam on the big lens. Somebody had taken the lens out, decorated it, and put it back.",
             "where": "Where was the lens smeared?", "how": "What was the jam put on with?", "did": "put the jam on the lens", "things": ["the feather duster", "the soup ladle", "the paintbrush", "the fountain pen", "the toothbrush", "the pastry bag"]},
            {"title": "The swapped photograph", "what": "The only photograph of the Orla comet has been replaced with a picture of a poached egg. The sealed frame was opened during the night and hung up again, quite straight.",
             "where": "Where was the frame opened?", "how": "What was it opened with?", "did": "swapped the photograph", "things": ["the compass needle", "the screwdriver", "the butter knife", "the tweezers", "the ice skate", "the tin opener"]},
            {"title": "The clock that ran backwards", "what": "The master clock was found running backwards, and the whole summit had breakfast at bedtime. It had been lifted from its shelf, tampered with, and put back.",
             "where": "Where was the clock tampered with?", "how": "What was used on it?", "did": "turned the master clock around", "things": ["the magnet", "the knitting needle", "the spanner", "the fork", "the coat hanger", "the pocket watch key"]}]},
    "lighthouse": {
        "title": "the lighthouse on Gull Rock", "stuck": "The sea is too high for the boat, and the rock is very small.", "limit": "before the boat comes",
        "places": [("the lamp room", "The big lens throws rainbows on the wall."), ("the spiral stairs", "Every sound here comes back twice."), ("the oil store", "It smells of rope and lamp oil."),
                   ("the kitchen", "A kettle has boiled itself dry."), ("the signal room", "Flags hang in the order of the alphabet."), ("the boat shed", "Nets sway though there's no wind."), ("the cellar", "The sea growls behind the wall.")],
        "roles": ["the lighthouse keeper", "a bird watcher", "a ghost researcher", "the relief keeper", "a painter of seascapes", "a radio operator", "a novelist", "the harbour master", "a kite maker", "a lobster fisher"],
        "deeds": [
            {"title": "The ghost of Gull Rock", "what": "At night a long moan went through the tower, and a green light with it. There's no ghost: this morning somebody's homemade haunting machine was found in pieces under the stairs.",
             "where": "Where was the machine set going?", "how": "What made the moan?", "did": "played the ghost", "things": ["the cello bow", "the watering can", "the foghorn", "the bellows", "the garden hose", "the gramophone"]},
            {"title": "The flag of the wrong country", "what": "In the morning the rock had declared itself a kingdom: a brand new flag, with a lobster on it, flew from the tower. The old one had been taken in and altered during the night.",
             "where": "Where was the flag altered?", "how": "What was it altered with?", "did": "made the lobster flag", "things": ["the sail needle", "the pinking shears", "the glue pot", "the bread knife", "the stapler", "the fishing line"]},
            {"title": "The storm log", "what": "The keeper's log for the famous storm, wanted by three museums, has gone from its iron box. The box was back in its place, and only a scratch gave the thief away.",
             "where": "Where was the box opened?", "how": "What was it opened with?", "did": "opened the iron box", "things": ["the boat hook", "the lobster fork", "the skeleton key", "the wire brush", "the marlinspike", "the frying pan"]}]},
}
NAMES = ["Agnes Bellweather", "Bruno Tamm", "Clara Voss", "Dmitri Orlo", "Edith Marrow", "Felix Quill", "Greta Lindqvist", "Hugo Pemberley", "Ines Falk", "Jasper Crane", "Kiki Morelle", "Lorenz Applegate",
         "Mabel Thornbury", "Nils Ostrow", "Odette Fairweather", "Percy Nightingale", "Quentin Dray", "Rosa Winterbourne", "Silas Penhallow", "Tilda Brackwater", "Ursula Finch", "Victor Hallow",
         "Wanda Brightwell", "Xaver Holm", "Yvette Sandoval", "Zeno Castellan"]
BEARDS = {"Bruno", "Dmitri", "Felix", "Hugo", "Jasper", "Lorenz", "Nils", "Percy", "Quentin", "Silas", "Victor", "Xaver", "Zeno"}      # whose portrait may have one
HAIR, SHOES, HANDS, HABITS = ("dark", "fair", "red", "grey"), ("boots", "heels", "soft shoes"), ("left", "right"), ("peppermint", "pipe smoke", "lavender", "coffee")
MOTIVES = ["money", "envy", "a grudge", "a lost bet", "a secret"]
HOURS = ["9 pm", "10 pm", "11 pm", "midnight", "1 am"]

GOSSIP = {"money": ["{y} owes money all over town.", "{y} asked me for a loan. Again.", "I saw {y}'s last bank letter. It was mostly red."],
          "envy": ["{y} can't bear it when somebody else gets the applause.", "{y} turned quite green at the praise last week.", "Nobody envies as hard as {y}."],
          "a grudge": ["{y} never forgave what was said at last year's dinner.", "{y} has carried a grudge since spring.", "There's an old quarrel there, and {y} keeps it warm."],
          "a lost bet": ["{y} lost a silly bet and had to do something bold.", "{y} made a bet at cards, and lost.", "{y} never could say no to a wager. Or win one."],
          "a secret": ["{y} has a secret and is terrified it'll come out.", "{y} burned a letter yesterday and watched until it was ash.", "Ask {y} about the past and the subject changes at once."]}
WHY_TRACE = {"money": "an unpaid bill", "envy": "a newspaper cutting with an angry moustache drawn on it", "a grudge": "a list headed 'Things I will not forget'", "a lost bet": "a playing card with 'you lost, now do it' on the back",
             "a secret": "half a burnt letter that begs somebody to keep quiet"}
HAIR_TRACE = "A single {v} hair is caught in a splinter"
SHOE_TRACE = {"boots": "The heavy print of a boot is pressed into the dust", "heels": "Small deep dents, as from heels, lead to the window and back", "soft shoes": "There's a smooth print without any tread, so soft shoes"}
HAND_TRACE = {"left": "The thumb marks on it are those of a left-handed person", "right": "The thumb marks on it are those of a right-handed person"}
HABIT_TRACE = {"peppermint": "It smells clearly of peppermint", "pipe smoke": "It smells clearly of pipe smoke", "lavender": "It smells clearly of lavender", "coffee": "There's a ring of coffee on it"}
CALM = ["Dust lies on everything, and nobody has touched it: it didn't happen here.", "Everything is exactly in its place. Whatever happened, it wasn't here.", "Not a scratch, not a crumb. This isn't the place.",
        "The cleaner's note from yesterday evening is still stuck over the door. Nobody did it in here."]
SCENE = ["Fresh scrapes on the floor, and tiny splinters: it was done either here or in {q}, and the splinters were carried from one to the other.",
         "Somebody has swept up here in a great hurry, and the sweepings lead to {q}. It was done in one of these two places.", "A chair stands where no chair should, with a cushion from {q} on it. It was done here or there."]
UNUSED = ["The lab is sure: {m} hasn't been used for weeks.", "Under the lens {m} is spotless, down to the old dust in the corners. It wasn't used.", "Nothing at all on {m}. It's innocent.", "The spider living on {m} hasn't been disturbed. That wasn't it."]
USED = ["The lab has it: {m} fits the marks exactly. This is what was used.", "The marks and {m} belong together like a lid and its pot. It was used last night.", "No doubt about {m}: fresh traces of the deed all over it."]
TIME_TRACE = ["A guest's diary lies open: the thing was seen and photographed, so it can only have happened at {t}.", "The night watch signed a slip here. By that slip it was done at {t}, and at no other hour.", "A cracked watch and the bell book together leave only {t}."]
WAS_ALONE = ["At {t} I was in {p}, all by myself.", "{t}? In {p}. Alone, before you ask.", "I spent {t} in {p}, with nobody but my thoughts."]
WAS_WITH = ["At {t} I was in {p}, and so {s}. Nobody else.", "{t}? In {p}, with {w}. Just us.", "I remember {t} well: {p}, together with {w} and nobody else."]
NEVER = ["{p}? I didn't set foot in there all night.", "I was never in {p} last night.", "You won't find anybody who saw me in {p}. I wasn't there."]
FINE = ["I looked in at {p} at {t}, and nothing had happened there up to then.", "At {t} I was in {p}. Not a thing out of place until then.", "{p} at {t}? Perfectly peaceful, and nothing had been touched."]
ODD = ["When I came to {p} at {t}, there were splinters everywhere: it had already happened there.", "{p} at {t}? A mess. Somebody had done it there before I came."]
HANDED = ["{y} does everything with the {h} hand", "{y} is {h}-handed", "I've watched {y} write: {h}-handed"]
SCENTED = {"peppermint": "is never without peppermints", "pipe smoke": "always smells of pipe smoke", "lavender": "wears far too much lavender", "coffee": "lives on coffee and spills half of it"}
