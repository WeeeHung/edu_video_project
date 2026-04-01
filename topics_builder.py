"""Generate the 1,000-topic scaffold for EduVideo."""

from __future__ import annotations

import json
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_PATH = PROJECT_ROOT / "topics.json"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def parse_lines(block: str) -> list[str]:
    return [line.strip() for line in block.splitlines() if line.strip()]


def dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        key = value.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


COMPANIES = dedupe(parse_lines("""
Apple
Microsoft
Google
Amazon
Meta
IBM
Intel
Nvidia
AMD
Oracle
Cisco
Adobe
Salesforce
Netflix
Tesla
Uber
Airbnb
PayPal
Block
Stripe
Shopify
eBay
OpenAI
Samsung Electronics
Sony
Nintendo
TSMC
ASML
Qualcomm
Broadcom
Dell
HP
Lenovo
Acer
Asus
Xiaomi
Huawei
Alibaba
Tencent
Baidu
ByteDance
JD.com
Meituan
Pinduoduo
SAP
Siemens
Ericsson
Nokia
ARM
Foxconn
Panasonic
LG
Canon
Nikon
Fujifilm
Hitachi
Fujitsu
NEC
Xerox
Motorola
BlackBerry
Palantir
Atlassian
Zoom
Slack
Dropbox
Spotify
Snap
Pinterest
Reddit
Roblox
Unity
Epic Games
Electronic Arts
Activision Blizzard
Sega
Booking Holdings
Expedia
Intuit
ServiceNow
Workday
Snowflake
Databricks
Cloudflare
Datadog
CrowdStrike
Okta
MongoDB
HubSpot
Twilio
Verizon
AT&T
Comcast
Disney
Warner Bros. Discovery
News Corp
New York Times Company
Pearson
Thomson Reuters
Bloomberg
Walmart
Costco
Target
Kroger
Carrefour
Tesco
Aldi
Lidl
7-Eleven
IKEA
Home Depot
Lowe's
Starbucks
McDonald's
Yum Brands
Coca-Cola
PepsiCo
Nestle
Unilever
Procter & Gamble
Colgate-Palmolive
Mondelez
Mars
Kraft Heinz
Danone
Heineken
AB InBev
Nike
Adidas
Puma
Lululemon
Zara
H&M
Uniqlo
Shein
LVMH
Hermes
Richemont
Estee Lauder
Sephora
Toyota
Honda
Nissan
Mazda
Subaru
Ford
General Motors
Stellantis
Volkswagen
BMW
Mercedes-Benz
Audi
Porsche
Ferrari
Hyundai
Kia
BYD
Geely
Boeing
Airbus
Lockheed Martin
RTX
General Electric
Honeywell
3M
DuPont
Caterpillar
John Deere
Bosch
Schneider Electric
Philips
Whirlpool
Haier
FedEx
UPS
DHL
Maersk
Union Pacific
CSX
Delta Air Lines
United Airlines
Ryanair
Southwest Airlines
JPMorgan Chase
Goldman Sachs
Morgan Stanley
BlackRock
Berkshire Hathaway
Visa
Mastercard
American Express
Robinhood
Charles Schwab
HSBC
Barclays
Deutsche Bank
UBS
Santander
BNP Paribas
Standard Chartered
Blackstone
KKR
Citigroup
ExxonMobil
Chevron
Shell
BP
TotalEnergies
Saudi Aramco
Petrobras
Equinor
NextEra Energy
Pfizer
Moderna
Johnson & Johnson
Roche
Novartis
Merck
AstraZeneca
Sanofi
Eli Lilly
Novo Nordisk
GSK
CVS Health
Walgreens Boots Alliance
UnitedHealth Group
Cigna
HCA Healthcare
McKesson
Cardinal Health
SpaceX
Blue Origin
WeWork
Standard Oil
Kodak
Polaroid
Hasbro
Mattel
Lego
Patagonia
REI
Decathlon
Under Armour
New Balance
Levi Strauss
Gap Inc
VF Corporation
Burberry
Chanel
Prada
Gucci
Armani
Reckitt
Henkel
Logitech
Garmin
GoPro
DJI
Goodyear
Michelin
Bridgestone
Tetra Pak
Accenture
Infosys
Tata Consultancy Services
Wipro
Capgemini
Cognizant
McKinsey & Company
Boston Consulting Group
Deloitte
PwC
EY
KPMG
LinkedIn
Indeed
Coursera
Duolingo
Kahoot
BYJU'S
Chegg
Skillshare
Udemy
Discord
Figma
Canva
Notion
Miro
GitHub
GitLab
Wise
Revolut
Nubank
Ant Group
Grab
GoTo
Rakuten
Mercado Libre
Sea Limited
Coupang
Oatly
Beyond Meat
Impossible Foods
Peloton
DoorDash
Instacart
Zillow
Compass
Turo
Hilton
Marriott
Tripadvisor
"""))

HISTORICAL_EVENTS = dedupe(parse_lines("""
Agricultural Revolution
Bronze Age Collapse
Unification of Ancient Egypt
Code of Hammurabi
Trojan War tradition
Founding of Rome
Greco-Persian Wars
Peloponnesian War
Conquests of Alexander the Great
Rise of the Maurya Empire
Punic Wars
Destruction of Carthage
Assassination of Julius Caesar
Augustan Settlement
Eruption of Mount Vesuvius
Jewish-Roman Wars
Crisis of the Third Century
Edict of Milan
Council of Nicaea
Fall of the Western Roman Empire
Justinian Plague
Rise of Islam
Battle of Tours
An Lushan Rebellion
Viking raid on Lindisfarne
Formation of the Abbasid Caliphate
Charlemagne's coronation
Norman Conquest
Investiture Controversy
First Crusade
Second Crusade
Third Crusade
Fourth Crusade
Magna Carta
Mongol conquest of Baghdad
Black Death
Hundred Years' War
Ming treasure voyages
Fall of Constantinople
Wars of the Roses
Printing Press Revolution
Spanish Inquisition
Columbian Exchange
Age of Discovery
Portuguese arrival in India
Spanish conquest of the Aztec Empire
Spanish conquest of the Inca Empire
Protestant Reformation
German Peasants' War
Council of Trent
St. Bartholomew's Day Massacre
Dutch Revolt
Defeat of the Spanish Armada
Tokugawa unification of Japan
Thirty Years' War
Mayflower voyage
English Civil War
Fronde in France
Glorious Revolution
Scientific Revolution
Great Northern War
War of the Spanish Succession
Atlantic slave trade expansion
Seven Years' War
American Revolution
French Revolution
Haitian Revolution
Napoleonic Wars
Louisiana Purchase
Abolition of the British slave trade
Latin American wars of independence
Greek War of Independence
First Opium War
Second Opium War
Trail of Tears
Revolutions of 1848
California Gold Rush
Taiping Rebellion
Crimean War
Indian Rebellion of 1857
American Civil War
Meiji Restoration
Franco-Prussian War
Unification of Italy
Unification of Germany
Paris Commune
Long Depression
Berlin Conference
Scramble for Africa
Mahdist War
Zulu War
First Boer War
Second Boer War
Sino-French War
Boxer Rebellion
Russo-Japanese War
Young Turk Revolution
Mexican Revolution
Xinhai Revolution
Balkan Wars
World War I
Armenian Genocide
Russian Revolution of 1917
Spanish Flu pandemic
Treaty of Versailles
Irish War of Independence
Tulsa race massacre
Turkish War of Independence
March on Rome
Great Kanto Earthquake
Great Depression
Holodomor
Nazi seizure of power
Long March
Italian invasion of Ethiopia
Spanish Civil War
Hindenburg disaster
Second Sino-Japanese War
Kristallnacht
Munich Agreement
World War II
Battle of Britain
Operation Barbarossa
Attack on Pearl Harbor
Battle of Midway
Battle of Stalingrad
D-Day
Warsaw Uprising
Holocaust
Atomic bombings of Hiroshima and Nagasaki
Founding of the United Nations
Nuremberg Trials
Partition of India
First Arab-Israeli War
Berlin Airlift
Chinese Communist Revolution
Korean War
Mau Mau Uprising
Death of Stalin
Montgomery bus boycott
Bandung Conference
Suez Crisis
Hungarian Uprising of 1956
Sputnik launch
Cuban Revolution
Great Leap Forward
Berlin Crisis of 1961
Bay of Pigs Invasion
Algerian War
Cuban Missile Crisis
March on Washington
Assassination of John F. Kennedy
Civil Rights Act of 1964
Six-Day War
Cultural Revolution
Prague Spring
Tet Offensive
Apollo 11 moon landing
Stonewall uprising
Yom Kippur War
Oil Crisis of 1973
Chilean coup of 1973
Watergate scandal
Fall of Saigon
Khmer Rouge takeover of Cambodia
Tangshan earthquake
Iranian Revolution
Soviet invasion of Afghanistan
Solidarity movement in Poland
Assassination of Indira Gandhi
Bhopal disaster
Chernobyl disaster
People Power Revolution
Tiananmen Square protests
Fall of the Berlin Wall
Romanian Revolution
German reunification
Dissolution of the Soviet Union
Gulf War
Los Angeles riots of 1992
Oslo Accords
Rwandan Genocide
End of apartheid in South Africa
First Chechen War
Oklahoma City bombing
Handover of Hong Kong
Asian Financial Crisis
Good Friday Agreement
Kosovo War
Columbine shooting
Dot-com bubble
9/11 attacks
US invasion of Afghanistan
Iraq War
Orange Revolution
Indian Ocean tsunami of 2004
Hurricane Katrina
Global Financial Crisis
Arab Spring
Syrian Civil War
Fukushima disaster
Death of Osama bin Laden
Euromaidan protests
Annexation of Crimea
Brexit referendum
Syrian refugee crisis
Rohingya crisis
COVID-19 pandemic
Beirut port explosion
Russian invasion of Ukraine
October 7 attacks and Gaza war
Battle of Marathon
Battle of Thermopylae
Battle of Salamis
Peloponnesian Sicilian Expedition
Founding of the Han Dynasty
Roman conquest of Britain
Year of the Four Emperors
Sack of Rome in 410
Battle of Hastings
Reconquista
Children's Crusade
Fall of Acre
Avignon Papacy
Peasants' Revolt of 1381
Battle of Agincourt
Sack of Constantinople
Mughal conquest of India
Defenestration of Prague
Peace of Westphalia
Salem witch trials
War of Jenkins' Ear
French and Indian War
Storming of the Bastille
Reign of Terror
Battle of Waterloo
Congress of Vienna
Peterloo Massacre
European Revolutions of 1830
Seneca Falls Convention
Berlin Revolutions of 1848
Dreyfus Affair
Wounded Knee Massacre
Fashoda Incident
Easter Rising
Balfour Declaration
Amritsar Massacre
Beer Hall Putsch
General Strike of 1926
Wall Street Crash of 1929
Dust Bowl
Abyssinia Crisis
Nanjing Massacre
Battle of El Alamein
Yalta Conference
Marshall Plan
NATO founding
Warsaw Pact founding
Little Rock crisis
Great Leap Forward famine
Freedom Rides
Assassination of Martin Luther King Jr.
May 1968 protests in France
Camp David Accords
Soviet-Afghan War
Iran hostage crisis
Bangladesh Liberation War
Munich Olympics massacre
Helsinki Accords
Argentine coup of 1976
Iran-Iraq War
AIDS crisis
Exxon Valdez oil spill
Velvet Revolution
Siege of Sarajevo
Dayton Agreement
Seattle WTO protests
Eurozone creation
Second Intifada
SARS outbreak
Madrid train bombings
London bombings of 2005
Deepwater Horizon spill
Rise of ISIS
Paris climate agreement
Grenfell Tower fire
Capitol attack of January 6
Battle of Actium
Fall of the Han Dynasty
Sack of Baghdad in 1258
Battle of Lepanto
Shimabara Rebellion
War of 1812
Decembrist Revolt
Crisis of 1873
Homestead Strike
Russian Revolution of 1905
Zimmermann Telegram
Partition of Palestine vote
Hungarian Revolution of 1989
Northern Ireland Troubles
First Intifada
Tunisian Revolution
"""))

ARTWORKS = dedupe(parse_lines("""
Mona Lisa
The Last Supper
Vitruvian Man
The School of Athens
The Birth of Venus
Primavera
David by Michelangelo
Pieta by Michelangelo
Sistine Chapel Ceiling
The Creation of Adam
The Arnolfini Portrait
The Garden of Earthly Delights
The Night Watch
Girl with a Pearl Earring
The Milkmaid
Las Meninas
Guernica
Les Demoiselles d'Avignon
The Weeping Woman
American Gothic
Nighthawks
The Starry Night
Sunflowers
Cafe Terrace at Night
The Potato Eaters
The Scream
Madonna by Munch
Impression, Sunrise
Water Lilies
Luncheon of the Boating Party
A Sunday Afternoon on the Island of La Grande Jatte
The Persistence of Memory
The Treachery of Images
The Son of Man
Liberty Leading the People
The Raft of the Medusa
The Third of May 1808
Saturn Devouring His Son
Whistler's Mother
The Kiss by Gustav Klimt
Judith and the Head of Holofernes by Klimt
The Kiss by Auguste Rodin
The Thinker
Venus de Milo
Winged Victory of Samothrace
Discobolus
Laocoon and His Sons
Augustus of Prima Porta
Terracotta Army
The Great Wave off Kanagawa
Fine Wind, Clear Morning
Thirty-Six Views of Mount Fuji
The Tale of Genji Scrolls
Pine Trees screen by Hasegawa Tohaku
Night Attack on the Sanjo Palace
Travelers Among Mountains and Streams
Along the River During the Qingming Festival
Dwelling in the Fuchun Mountains
Admonitions Scroll
Han Xizai Night Banquet
A Thousand Li of Rivers and Mountains
Nataraja bronze
Ajanta cave murals
Sanchi Stupa
Taj Mahal
The Ardabil Carpet
Blue Quran
Dome of the Rock
Alhambra
Benin Bronzes
Ife Heads
Nkisi Nkondi
Great Zimbabwe stone architecture
Moai of Easter Island
Olmec Colossal Heads
Aztec Sun Stone
Machu Picchu
Parthenon sculptures
Standard of Ur
Bust of Nefertiti
Mask of Tutankhamun
Ishtar Gate
Bayeux Tapestry
Book of Kells
Lindisfarne Gospels
Chartres Cathedral
Notre-Dame de Paris
Bamiyan Buddhas
A Bar at the Folies-Bergere
Olympia
Le Dejeuner sur l'herbe
The Card Players
Mont Sainte-Victoire
The Sleeping Gypsy
No. 5, 1948
Blue Poles
Orange and Yellow
Vir Heroicus Sublimis
Broadway Boogie Woogie
Composition VIII
Black Square
Fountain by Duchamp
Bicycle Wheel
Lobster Telephone
Christina's World
Self-Portrait with Thorn Necklace and Hummingbird
The Two Fridas
Napoleon Crossing the Alps
Wanderer Above the Sea of Fog
Abbey in the Oakwood
Ophelia
The Hay Wain
The Fighting Temeraire
The Swing
The Oath of the Horatii
The Death of Marat
The Gleaners
The Angelus
Bal du moulin de la Galette
A Burial at Ornans
The Stone Breakers
Campbell's Soup Cans
Marilyn Diptych
Balloon Dog
Rabbit by Jeff Koons
Untitled Film Stills
Migrant Mother
Moon and Half Dome
Afghan Girl
Lunch Atop a Skyscraper
The Sleeping Venus by Giorgione
The Tempest by Giorgione
The Ambassadors by Holbein
Hunters in the Snow
View of Delft
The Anatomy Lesson of Dr. Nicolaes Tulp
Las Hilanderas
The Rokeby Venus
The Blue Boy
A Rake's Progress
The Nightmare
The Death of Sardanapalus
The Gross Clinic
Arrangement in Grey and Black No. 1
The Boating Party
The Bathers by Cezanne
Where Do We Come From? What Are We? Where Are We Going?
Spirit of the Dead Watching
The Yellow Christ
Vision After the Sermon
The Dance by Matisse
Woman with a Hat
The Red Studio
The Joy of Life
The Sleeping Muse
Bird in Space
Unique Forms of Continuity in Space
The City Rises
Metropolis by George Grosz
The Lovers by Magritte
Golconda
Time Transfixed
Nude Descending a Staircase, No. 2
The Bride Stripped Bare by Her Bachelors, Even
The Flame by Pollock
Autumn Rhythm
Lavender Mist
Woman I by de Kooning
Mountains and Sea
Canyon by Rauschenberg
Erased de Kooning Drawing
One and Three Chairs
Equivalent VIII
Spiral Jetty
The Gates by Christo and Jeanne-Claude
Maman by Louise Bourgeois
Infinity Mirror Room
No Woman, No Cry by Chris Ofili
Untitled by Jean-Michel Basquiat 1982
Do Women Have to Be Naked to Get into the Met. Museum?
The Physical Impossibility of Death in the Mind of Someone Living
For the Love of God
Cloud Gate
A Bigger Splash
Portrait of an Artist Pool with Two Figures
The Migration Series
Jacob Lawrence panel 1 of The Migration Series
The Banjo Lesson
The Problem We All Live With
Rosie the Riveter by Norman Rockwell
The Dinner Party
The Bay by Helen Frankenthaler
Self-Portrait with Cropped Hair
The Tree of Life by Klimt
The Storm on the Sea of Galilee
The Jewish Bride
The Lady with an Ermine
Saint George and the Dragon by Raphael
The Triumph of Death by Bruegel
Girl Before a Mirror
Three Musicians
Massacre in Korea
The Broken Column
Henry VIII portrait by Holbein
The Wilton Diptych
The Ghent Altarpiece
The Maesta by Duccio
Arena Chapel frescoes
Lamentation by Giotto
The Last Judgment by Michelangelo
The Calling of Saint Matthew
Judith Slaying Holofernes by Artemisia Gentileschi
The Night Cafe
Irises
Bedroom in Arles
Wheatfield with Crows
Haystacks by Monet
Rouen Cathedral series
The Bridge in Curve at Argenteuil
Woman with a Parasol
Dance at Le Moulin de la Galette
The Floor Scrapers
The Ballet Class
Little Dancer of Fourteen Years
Paris Street, Rainy Day
The Sower by Millet
"""))

TECH_CONCEPTS = dedupe(parse_lines("""
Binary numbers
Logic gates
Transistors
Integrated circuits
Microprocessors
Semiconductors
Moore's Law
CPU architecture
GPU computing
ARM architecture
x86 architecture
RAM
Cache memory
Solid-state drives
Hard disk drives
Filesystems
Operating systems
Computer kernels
Virtual memory
Compilers
Interpreters
Assembly language
Object-oriented programming
Functional programming
Version control
Git
Databases
SQL
NoSQL databases
Indexing
Hash tables
Data compression
JPEG compression
PNG image format
MP3 audio compression
Video codecs
Streaming media
Content delivery networks
Web browsers
Rendering engines
HTML
CSS
JavaScript
TypeScript
WebAssembly
APIs
REST APIs
GraphQL
JSON
XML
Cookies
Sessions
JWTs
OAuth
Single sign-on
Multi-factor authentication
Public key cryptography
Digital signatures
TLS
HTTPS
DNS
IP addresses
TCP
UDP
Packets
Routing
Load balancers
Reverse proxies
Firewalls
VPNs
Wi-Fi
Bluetooth
NFC
RFID
5G networks
Fiber optics
Satellites
GPS
Touchscreens
LCD displays
OLED displays
E-ink displays
Image sensors
Accelerometers
Gyroscopes
Lidar
Radar
Sonar
X-rays
CT scans
MRI
Ultrasound imaging
CRISPR
mRNA vaccines
Lithium-ion batteries
Solar panels
Wind turbines
Nuclear fission
Heat pumps
Refrigeration cycle
Electric motors
Robotics
Industrial automation
3D printing
Drones
Autonomous vehicles
Internet of Things
Smart grids
Cloud computing
Virtualization
Containers
Docker
Kubernetes
Serverless computing
Edge computing
Distributed systems
Consensus algorithms
CAP theorem
Message queues
Pub-sub systems
Event streaming
Kafka
Redis
Caching
Microservices
Monolith architecture
Feature flags
Observability
Logs metrics and tracing
Data lakes
Data warehouses
ETL pipelines
MapReduce
Search engines
PageRank
Recommendation systems
Machine learning
Neural networks
Transformers
Large language models
Embeddings
Vector databases
Retrieval-augmented generation
Fine-tuning
Prompt engineering
Computer vision
Optical character recognition
Speech recognition
Text to speech
Voice assistants
QR codes
Barcodes
Computer graphics
Ray tracing
Game engines
Simulation software
Blockchain
Proof of work
Proof of stake
Smart contracts
Digital wallets
Biometrics
Facial recognition
Fingerprints and sensors
Browser cookies
Ad tracking pixels
Spam filters
Email protocols
SMS messaging
Push notifications
Geofencing
Augmented reality
Virtual reality
Digital twins
Recommendation ranking systems
A/B testing
Personalization systems
Data privacy engineering
Differential privacy
Homomorphic encryption
Zero-knowledge proofs
Compiler optimization
Garbage collection
Memory safety
Concurrency
Parallel computing
Thread pools
GPU parallelism
Quantum computing
Boolean algebra
Error correction codes
Checksums
RAID storage
Backup systems
Disaster recovery
Identity management
DNS caching
Payment gateways
Card networks
Fraud detection systems
High-frequency trading systems
Electronic health records
Wearable sensors
Smart home automation
Battery management systems
Hydrogen fuel cells
Carbon capture technology
Desalination technology
Supply chain software
Warehouse automation
Recommendation feed algorithms
Crowdsourcing platforms
Digital maps
Location services
Ride-hailing dispatch systems
Food delivery logistics
Recommender cold-start problem
API rate limiting
Circuit breakers in software
Feature stores
Time-series databases
Search indexing
Inverted indexes
Domain-driven design
Zero trust security
Single-page applications
Static site generation
CDN edge caching
Password hashing
Secure enclaves
Trusted platform modules
USB standards
HDMI standards
Bluetooth Low Energy
Mesh networking
E-commerce checkout systems
Digital identity wallets
"""))


COMPANIES = COMPANIES[:300]
HISTORICAL_EVENTS = HISTORICAL_EVENTS[:300]
ARTWORKS = ARTWORKS[:200]
TECH_CONCEPTS = TECH_CONCEPTS[:200]

assert len(COMPANIES) == 300, len(COMPANIES)
assert len(HISTORICAL_EVENTS) == 300, len(HISTORICAL_EVENTS)
assert len(ARTWORKS) == 200, len(ARTWORKS)
assert len(TECH_CONCEPTS) == 200, len(TECH_CONCEPTS)


def build_topics() -> dict:
    slug_counts: dict[str, int] = {}
    topics: list[dict] = []

    def unique_slug(text: str) -> str:
        base = slugify(text)
        count = slug_counts.get(base, 0)
        slug_counts[base] = count + 1
        return base if count == 0 else f"{base}-{count + 1}"

    def add_topics(items: list[str], niche: str, prefix: str, note_template: str) -> None:
        for index, title in enumerate(items, start=1):
            topics.append(
                {
                    "id": f"{prefix}-{index:03d}",
                    "slug": unique_slug(title),
                    "niche": niche,
                    "title": title,
                    "framing_note": note_template.format(title=title),
                }
            )

    add_topics(
        COMPANIES,
        "company_history",
        "company",
        "Explain how {title} grew, what problem it solved, what incentives shaped it, and how it affects everyday life now.",
    )
    add_topics(
        HISTORICAL_EVENTS,
        "historical_event",
        "event",
        "Explain what caused {title}, why it escalated, what changed because of it, and how its effects still shape modern life.",
    )
    add_topics(
        ARTWORKS,
        "artwork_history",
        "artwork",
        "Explain the context, symbolism, technique, and lasting influence of {title} in a way that feels vivid and useful.",
    )
    add_topics(
        TECH_CONCEPTS,
        "tech_concept",
        "tech",
        "Explain the history of {title}, who invented it or contributed major breakthroughs, how it works, why it spread, and where it quietly affects daily life.",
    )

    return {
        "version": "1.0",
        "counts": {
            "company_history": len(COMPANIES),
            "historical_event": len(HISTORICAL_EVENTS),
            "artwork_history": len(ARTWORKS),
            "tech_concept": len(TECH_CONCEPTS),
            "total": len(topics),
        },
        "topics": topics,
    }


if __name__ == "__main__":
    payload = build_topics()
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(json.dumps(payload["counts"], indent=2))
