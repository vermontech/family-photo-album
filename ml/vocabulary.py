"""The everyday words somebody might type. Each one is run past every picture once, on your Mac,
so the family Mac needs no model: the search box just looks the word up."""
from __future__ import annotations

# one line per theme; entries are comma separated
PLAIN = """
beach, ocean, waves, sand, sand castle, seashell, lighthouse, pier, dock, harbor, island, cliff, coast, tide pool
lake, river, stream, creek, pond, waterfall, swamp, marsh, fountain, puddle, ice, iceberg
mountain, hill, valley, canyon, desert, cave, forest, woods, field, meadow, pasture, farm, barn, silo, vineyard, orchard
tree, pine tree, palm tree, oak tree, fallen leaves, autumn leaves, bare branches, tree stump, log, bush, grass, moss
flower, rose, tulip, sunflower, daisy, lily, orchid, lilac, daffodil, wildflowers, bouquet, flower pot, garden, vegetable garden
sky, clouds, sunset, sunrise, rainbow, lightning, fog, rain, storm, snow, snowflakes, moon, stars, night sky, fireworks
snowman, sledding, skiing, snowboarding, ice skating, snowball fight, shoveling snow, icicles, christmas lights
dog, puppy, golden retriever, black dog, small dog, cat, kitten, black cat, orange cat, rabbit, hamster, guinea pig
horse, pony, cow, pig, sheep, goat, chicken, rooster, duck, goose, turkey, donkey, llama, alpaca
bird, eagle, hawk, owl, hummingbird, seagull, swan, pelican, parrot, peacock, flamingo, penguin
deer, moose, bear, fox, squirrel, chipmunk, raccoon, skunk, frog, turtle, snake, lizard, butterfly, bee, spider
fish, shark, dolphin, whale, seal, sea lion, crab, lobster, starfish, jellyfish, aquarium
elephant, giraffe, lion, tiger, monkey, gorilla, zebra, kangaroo, camel, alligator, zoo
baby, toddler, little girl, little boy, children, teenager, woman, man, old woman, old man, couple, family
group of people, crowd, twins, bride, groom, bridesmaids, flower girl, graduate, soldier, police officer, firefighter
santa claus, clown, mascot, chef, nurse, cowboy, princess, pirate, superhero, witch, vampire, ghost
smiling, laughing, crying, sleeping, yawning, hugging, kissing, holding hands, waving, pointing, making a funny face
sitting, standing, lying down, jumping, running, walking, dancing, singing, climbing, crawling, swinging
swimming, diving, splashing, surfing, kayaking, canoeing, sailing, rowing, fishing, water skiing, tubing
hiking, camping, biking, horseback riding, roller skating, skateboarding, golfing, bowling, archery, hunting
baseball, softball, soccer, football, basketball, hockey, volleyball, tennis, gymnastics, wrestling, karate, track race
cheerleading, ballet, marching band, parade, concert, recital, school play, talent show, award ceremony, trophy, medal
cooking, baking, grilling, barbecue, picnic, eating, drinking, toast with glasses, dinner table, holiday feast
cake, birthday cake, cupcakes, wedding cake, pie, cookies, gingerbread house, candy, ice cream, chocolate, donuts
pizza, hamburger, hot dog, sandwich, salad, soup, pasta, seafood, lobster dinner, turkey dinner, fruit, vegetables, bread
coffee, tea, wine, beer, cocktail, juice, milk bottle
birthday party, candles, balloons, presents, wrapping paper, party hats, streamers, confetti, pinata
christmas tree, christmas stocking, ornaments, wreath, nativity scene, snow globe, easter eggs, easter basket, easter bunny
pumpkin, jack o lantern, halloween costume, thanksgiving table, american flag, sparklers, valentine hearts, menorah
wedding, wedding dress, wedding rings, church, altar, baptism, funeral flowers, graveyard, graduation gown, prom dress
house, cabin, cottage, apartment building, mansion, shed, garage, porch, deck, patio, backyard, driveway, fence, gate
kitchen, living room, bedroom, bathroom, dining room, office, classroom, hospital room, restaurant, bar, store, hotel room
couch, armchair, bed, crib, high chair, rocking chair, table, desk, bookshelf, fireplace, window, door, stairs, mirror
television, computer, laptop, telephone, camera, radio, clock, lamp, vase, painting, framed photographs, quilt, blanket
toy, teddy bear, doll, dollhouse, building blocks, lego, train set, toy car, puzzle, board game, playing cards, video game
swing set, slide, sandbox, playground, trampoline, inflatable bounce house, kiddie pool, swimming pool, hot tub
car, old car, convertible, pickup truck, jeep, van, school bus, bus, motorcycle, bicycle, tricycle, wagon, stroller, car seat
tractor, lawn mower, fire truck, police car, ambulance, construction equipment, four wheeler, snowmobile, golf cart
boat, sailboat, motorboat, canoe, kayak, cruise ship, ferry, ship, airplane, helicopter, hot air balloon, train, trolley
city street, skyscraper, bridge, tower, statue, monument, museum, castle, cathedral, stadium, theater, market
amusement park, roller coaster, ferris wheel, carousel, water park, carnival, state fair, county fair
road, highway, trail, boardwalk, railroad tracks, street sign, map, flag, mailbox, neon sign, billboard
book, newspaper, letter, handwritten note, greeting card, certificate, drawing by a child, report card, receipt, menu
guitar, piano, drums, violin, trumpet, flute, saxophone, microphone, sheet music
hat, baseball cap, cowboy hat, sunglasses, glasses, scarf, mittens, boots, sandals, bare feet, jewelry, necklace, watch
dress, skirt, suit and tie, tuxedo, uniform, pajamas, bathing suit, bikini, life jacket, winter coat, raincoat, costume, apron
backpack, suitcase, purse, umbrella, beach umbrella, beach towel, tent, campfire, sleeping bag, lantern, grill, cooler
selfie, portrait, close up face, hands, feet, back of a head, shadow, silhouette, reflection in water, view from above
view from an airplane, view out a car window, black and white photograph, old faded photograph, scanned photograph
blurry picture, screenshot, document, x ray, ultrasound picture, tattoo, injury with a bandage, cast on an arm
new york city, statue of liberty, washington monument, golden gate bridge, eiffel tower, disney castle, grand canyon
niagara falls, white house, las vegas strip, palm beach, red rocks, cactus, redwood trees, geyser
paintball, fencing, boxing, weightlifting, yoga, treadmill, scooter, kite, frisbee, hula hoop, jump rope
pottery, knitting, sewing, painting a picture, gardening, mowing the lawn, raking leaves, washing a car, moving boxes
"""

COLORS = ["red", "blue", "green", "yellow", "pink", "purple", "orange", "white", "black", "brown", "gray", "gold"]
COLORED = ["dress", "shirt", "sweater", "jacket", "coat", "hat", "shoes", "swimsuit", "costume", "car", "truck",
           "house", "boat", "bicycle", "flowers", "balloon", "blanket", "couch", "chair", "wall", "door", "bird",
           "dog", "cat", "horse", "sky", "water", "leaves", "hair", "umbrella", "tent", "bag",
           "pants", "shorts", "skirt", "boots", "scarf", "uniform", "bus", "barn", "tractor", "kayak", "bed", "tablecloth"]
WHO = ["baby", "little girl", "little boy", "woman", "man", "children", "family", "couple", "dog",
       "toddler", "teenager", "old woman", "old man", "cat", "group of people"]
WHERE = ["at the beach", "in the snow", "in a pool", "in a boat", "in the kitchen", "in the backyard", "at a table",
         "on a couch", "with a christmas tree", "with a birthday cake", "at a wedding", "in a car", "by a lake",
         "in a garden", "in a church", "at a restaurant", "in the woods", "on a mountain", "with flowers",
         "with a dog", "with a cat", "sleeping", "eating", "playing", "smiling", "with presents", "at night",
         "on a porch", "in the city", "with a horse"]


def all_words() -> list[str]:
    words = [w.strip() for line in PLAIN.strip().splitlines() for w in line.split(",")]
    words += [f"{c} {thing}" for thing in COLORED for c in COLORS]
    words += [f"{who} {where}" for who in WHO for where in WHERE]
    return list(dict.fromkeys(w for w in words if w))
