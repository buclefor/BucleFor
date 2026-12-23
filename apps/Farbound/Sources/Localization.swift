import Foundation

/// The game speaks Spanish when the device's first language is Spanish, and English otherwise.
/// Every text on screen passes through `Loc.tr`, so the code keeps its English strings as keys.
enum Loc {
    static let spanish: Bool = {
        let code = Locale.preferredLanguages.first ?? Locale.current.identifier
        return code.lowercased().hasPrefix("es")
    }()

    static func tr(_ text: String) -> String {
        guard spanish, !text.isEmpty else { return text }
        if let found = words[text] { return found }
        for rule in rules {
            if let result = rule.apply(text) { return result }
        }
        let parts = text.split(separator: " ").map(String.init)
        if parts.count == 2, let place = placeName(parts[0], parts[1]) { return place }
        return text
    }

    // MARK: Fixed texts

    private static let words: [String: String] = [
        // Title, saves and creator.
        "New Game": "Nueva partida", "Continue": "Continuar", "Options": "Opciones", "Saved games": "Partidas guardadas",
        "Saves": "Partidas", "Play": "Jugar", "Back": "Atrás", "Start": "Empezar", "Delete": "Borrar", "Cancel": "Cancelar",
        "Character": "Personaje", "Random look": "Al azar", "Name": "Nombre", "Body": "Cuerpo", "Male": "Hombre",
        "Female": "Mujer", "Skin": "Piel", "Save name": "Partida", "Seed": "Semilla", "Dice": "Dado", "Hero name": "Nombre",
        "My island": "Mi isla", "Any word or number": "Palabra o número",
        "The same seed always makes the same map.": "La misma semilla crea siempre el mismo mapa.",
        "Raising the islands": "Alzando las islas",
        // Wardrobe.
        "Face": "Cara", "Hair": "Pelo", "Head": "Cabeza", "Top": "Torso", "Bottom": "Piernas", "Shoes": "Calzado", "Back gear": "Espalda",
        "Classic": "Clásica", "Big eyes": "Ojos grandes", "Narrow eyes": "Ojos finos", "Sleepy": "Dormilona", "Freckles": "Pecas",
        "Beard": "Barba", "Moustache": "Bigote", "Scar": "Cicatriz", "Blush": "Rubor",
        "Short": "Corto", "Messy": "Revuelto", "Long": "Largo", "Ponytail": "Coleta", "Braid": "Trenza", "Bun": "Moño",
        "Spiky": "De punta", "Bob": "Media melena", "Bald": "Calvo",
        "Nothing": "Nada", "Hood": "Capucha", "Hat": "Sombrero", "Bandana": "Pañuelo", "Cap": "Gorra", "Circlet": "Diadema",
        "Tunic": "Túnica", "T-shirt": "Camiseta", "Tank top": "Tirantes", "Vest": "Chaleco", "Sweater": "Jersey",
        "Bikini top": "Top de bikini", "Armor": "Armadura", "Long coat": "Abrigo largo",
        "Pants": "Pantalón", "Shorts": "Pantalón corto", "Skirt": "Falda", "Long skirt": "Falda larga",
        "Swim trunks": "Bañador", "Bikini": "Bikini",
        "Boots": "Botas", "Tall boots": "Botas altas", "Sandals": "Sandalias", "Barefoot": "Descalzo",
        "Cape": "Capa", "Scarf": "Bufanda",
        // Items.
        "Coins": "Monedas", "Wood": "Madera", "Stone": "Piedra", "Berries": "Bayas", "Flowers": "Flores",
        "Slime goo": "Baba de slime", "Fruit": "Fruta", "Mushrooms": "Setas", "Potion": "Poción", "Coal": "Carbón",
        "Copper": "Cobre", "Bronze": "Bronce", "Iron": "Hierro", "Gold": "Oro", "Diamond": "Diamante",
        // Tools, stations and enemies.
        "Pickaxe": "Pico", "Axe": "Hacha", "Sword": "Espada", "Shop": "Tienda", "Forge": "Forja", "Backpack": "Mochila",
        "Slime": "Slime", "Beetle": "Escarabajo", "Bat": "Murciélago", "Scorpion": "Escorpión", "Golem": "Gólem", "Shroom": "Setamón",
        // Biomes.
        "Meadow": "Pradera", "Forest": "Bosque", "Blossom": "Floresta", "Desert": "Desierto", "Snow": "Nieve",
        // Game screens.
        "Buy": "Comprar", "Sell all": "Vender todo", "Upgrade": "Mejorar", "Max level": "Nivel máximo", "Unlock": "Desbloquear",
        "Knocked out!": "¡Has caído!", "LEVEL UP!": "¡SUBES DE NIVEL!", "Level": "Nivel", "XP": "XP",
        "Tap a berry or a potion to heal": "Toca una baya o una poción para curarte",
        "Save & quit": "Guardar y salir",
        // Options.
        "Audio": "Sonido", "Display": "Pantalla", "Game": "Juego", "Debug": "Depurar", "Screen": "Pantalla",
        "Sounds: On": "Efectos: sí", "Sounds: Off": "Efectos: no", "Music: On": "Música: sí", "Music: Off": "Música: no",
        "Auto": "Auto", "Landscape": "Horizontal", "Portrait": "Vertical",
        "Turns with your device": "Gira con el móvil", "Stays fixed": "Se queda fija",
        "Debug tab shown": "Depurar visible", "Screen turning": "Giro de pantalla",
        // Debug.
        "Player": "Jugador", "Items": "Objetos", "World": "Mundo", "Enemies": "Enemigos", "Amount": "Cantidad",
        "Full health": "Vida completa", "Go home": "Volver a casa", "Reset level & tools": "Reiniciar nivel y útiles",
        "God mode: On": "Invencible: sí", "God mode: Off": "Invencible: no", "Fast walk: On": "Andar rápido: sí",
        "Fast walk: Off": "Andar rápido: no", "50 of every item": "50 de cada objeto", "Unlock all islands": "Abrir todas las islas",
        "Defeat all enemies": "Derrotar enemigos", "Ring": "Anillo", "Tier": "Nivel de isla",
    ]

    // MARK: Island names

    /// Place nouns with their gender (true = feminine) and plural.
    private static let places: [String: (String, Bool, Bool)] = [
        "Meadow": ("Pradera", true, false), "Fields": ("Campos", false, true), "Downs": ("Lomas", true, true),
        "Green": ("Prado", false, false), "Pasture": ("Dehesa", true, false), "Woods": ("Bosques", false, true),
        "Pines": ("Pinos", false, true), "Thicket": ("Espesura", true, false), "Forest": ("Selva", true, false),
        "Timberland": ("Arboleda", true, false), "Grove": ("Soto", false, false), "Gardens": ("Jardines", false, true),
        "Petals": ("Pétalos", false, true), "Orchard": ("Huerto", false, false), "Bloom": ("Floresta", true, false),
        "Dunes": ("Dunas", true, true), "Sands": ("Arenas", true, true), "Mesa": ("Meseta", true, false),
        "Flats": ("Llanos", false, true), "Oasis": ("Oasis", false, false), "Peaks": ("Cumbres", true, true),
        "Tundra": ("Tundra", true, false), "Frost": ("Escarcha", true, false), "Glacier": ("Glaciar", false, false),
        "Snowfield": ("Nevero", false, false),
    ]
    /// Adjectives: masculine and feminine forms (plural adds s or es).
    private static let adjectives: [String: (String, String)] = [
        "Sunny": ("Soleado", "Soleada"), "Misty": ("Brumoso", "Brumosa"), "Quiet": ("Callado", "Callada"),
        "Golden": ("Dorado", "Dorada"), "Old": ("Viejo", "Vieja"), "Windy": ("Ventoso", "Ventosa"),
        "Silver": ("Plateado", "Plateada"), "Hidden": ("Oculto", "Oculta"), "Amber": ("Ambarino", "Ambarina"),
        "Far": ("Lejano", "Lejana"), "Lonely": ("Solitario", "Solitaria"), "Bright": ("Radiante", "Radiante"),
        "Shady": ("Umbrío", "Umbría"), "Crystal": ("Cristalino", "Cristalina"), "Red": ("Rojo", "Roja"),
        "Wild": ("Salvaje", "Salvaje"), "Hollow": ("Hundido", "Hundida"), "Echo": ("Resonante", "Resonante"),
        "Mossy": ("Musgoso", "Musgosa"), "Copper": ("Cobrizo", "Cobriza"), "Whisper": ("Susurrante", "Susurrante"),
        "Ember": ("Ardiente", "Ardiente"), "Azure": ("Azulado", "Azulada"), "Rusty": ("Oxidado", "Oxidada"),
    ]

    private static func placeName(_ adjective: String, _ noun: String) -> String? {
        guard let place = places[noun], let forms = adjectives[adjective] else { return nil }
        var word = place.1 ? forms.1 : forms.0
        if place.2 { word += "aeiouáéíóú".contains(word.last!) ? "s" : "es" }
        return "\(place.0) \(word)"
    }

    // MARK: Texts with numbers or names in them

    private struct Rule {
        let regex: NSRegularExpression
        let build: ([String]) -> String

        init(_ pattern: String, _ build: @escaping ([String]) -> String) {
            regex = try! NSRegularExpression(pattern: "^" + pattern + "$")
            self.build = build
        }

        func apply(_ text: String) -> String? {
            let range = NSRange(text.startIndex..., in: text)
            guard let match = regex.firstMatch(in: text, range: range) else { return nil }
            let groups = (0..<match.numberOfRanges).map { index -> String in
                guard let r = Range(match.range(at: index), in: text) else { return "" }
                return String(text[r])
            }
            return build(groups)
        }
    }

    private static let rules: [Rule] = [
        Rule(#"Home Meadow"#) { _ in "Pradera del Hogar" },
        Rule(#"(#\d+) Unknown land"#) { "\($0[1]) Tierra desconocida" },
        Rule(#"(#\d+) (.+)"#) { "\($0[1]) \(tr($0[2]))" },
        Rule(#"You have (\d+)  -  (\d+) for (\d+)c"#) { "Tienes \($0[1])  -  \($0[2]) por \($0[3])m" },
        Rule(#"Sell (\d+) \+(\d+)"#) { "Vender \($0[1]) +\($0[2])" },
        Rule(#"All (\d+) \+(\d+)"#) { "Todo \($0[1]) +\($0[2])" },
        Rule(#"You need (\d+) coins"#) { "Necesitas \($0[1]) monedas" },
        Rule(#"Reach level (\d+) to settle here"#) { "Llega al nivel \($0[1]) para asentarte aquí" },
        Rule(#"Tier (\d+) islands need level (\d+)"#) { "Las islas de nivel \($0[1]) piden nivel \($0[2])" },
        Rule(#"Heals (\d+)  -  you have (\d+)"#) { "Cura \($0[1])  -  tienes \($0[2])" },
        Rule(#"Islands owned: (\d+)/(\d+)"#) { "Islas tuyas: \($0[1])/\($0[2])" },
        Rule(#"Level (\d+)  -  XP (\d+)/(\d+)"#) { "Nivel \($0[1])  -  XP \($0[2])/\($0[3])" },
        Rule(#"Level (\d+)"#) { "Nivel \($0[1])" },
        Rule(#"Lv ?(\d+)"#) { "Nv \($0[1])" },
        Rule(#"(.+) needs a level (\d+) pickaxe"#) { "\(tr($0[1])) necesita un pico de nivel \($0[2])" },
        Rule(#"(.+)'s journey"#) { "El viaje de \($0[1])" },
        Rule(#"(.+)  -  seed (.+)  -  (\d+) of (\d+) islands"#) { "\($0[1])  -  semilla \($0[2])  -  \($0[3]) de \($0[4]) islas" },
        Rule(#"Delete "(.+)"\? This cannot be undone\."#) { "¿Borrar \"\($0[1])\"? No se puede deshacer." },
        Rule(#"Give (\d+) coins"#) { "Dar \($0[1]) monedas" },
        Rule(#"Give (\d+) XP"#) { "Dar \($0[1]) XP" },
        Rule(#"Give (\d+) (.+)"#) { "Dar \($0[1]) \(tr($0[2]))" },
        Rule(#"Set level (\d+)"#) { "Poner nivel \($0[1])" },
        Rule(#"Spawn (\d+) here"#) { "Crear \($0[1]) aquí" },
        Rule(#"Unlock up to ring (\d+)"#) { "Abrir hasta anillo \($0[1])" },
        Rule(#"Unlock up to tier (\d+)"#) { "Abrir hasta nivel \($0[1])" },
        Rule(#"\+(\d+) (.+)"#) { "+\($0[1]) \(tr($0[2]))" },
        Rule(#"(.+) \((\d+)\)"#) { "\(tr($0[1])) (\($0[2]))" },
        Rule(#"(.+): (\d+)"#) { "\(tr($0[1])): \($0[2])" },
        Rule(#"(.+) Lv (\d+)"#) { "\(tr($0[1])) Nv \($0[2])" },
    ]
}
