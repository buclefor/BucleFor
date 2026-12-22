import SpriteKit
import UIKit

enum ItemKind: String, CaseIterable, Identifiable, Codable {
    case coin, wood, stone, berry, flower, goo, fruit, mushroom, potion
    case coal, copper, bronze, iron, gold, diamond

    var id: String { rawValue }
    var textureName: String { "item_" + rawValue }

    var title: String {
        switch self {
        case .coin: return "Coins"
        case .wood: return "Wood"
        case .stone: return "Stone"
        case .berry: return "Berries"
        case .flower: return "Flowers"
        case .goo: return "Slime goo"
        case .fruit: return "Fruit"
        case .mushroom: return "Mushrooms"
        case .potion: return "Potion"
        case .coal: return "Coal"
        case .copper: return "Copper"
        case .bronze: return "Bronze"
        case .iron: return "Iron"
        case .gold: return "Gold"
        case .diamond: return "Diamond"
        }
    }
}

struct Drop {
    let item: ItemKind
    let amount: ClosedRange<Int>
    let chance: CGFloat
}

/// Veins of ore in the rocks. The more valuable the ore, the rarer and tougher its vein,
/// the farther from home it starts to appear and the better the pickaxe it needs.
enum Ore: String, CaseIterable {
    case coal, copper, bronze, iron, gold, diamond

    var item: ItemKind {
        switch self {
        case .coal: return .coal
        case .copper: return .copper
        case .bronze: return .bronze
        case .iron: return .iron
        case .gold: return .gold
        case .diamond: return .diamond
        }
    }

    var health: Int {
        switch self {
        case .coal: return 6
        case .copper: return 8
        case .bronze: return 10
        case .iron: return 13
        case .gold: return 16
        case .diamond: return 22
        }
    }

    var pickaxeLevel: Int {
        switch self {
        case .coal, .copper, .bronze: return 1
        case .iron, .gold: return 2
        case .diamond: return 3
        }
    }

    /// How common the ore is overall, before biome and distance.
    private var rarity: Double {
        switch self {
        case .coal: return 10
        case .copper: return 7
        case .bronze: return 5
        case .iron: return 4
        case .gold: return 2.5
        case .diamond: return 1.2
        }
    }

    /// Distance from home, in tiles, where the ore starts to show up.
    private var startDistance: CGFloat {
        switch self {
        case .coal: return 0
        case .copper: return 0.4
        case .bronze: return 0.8
        case .iron: return 1.1
        case .gold: return 1.5
        case .diamond: return 1.9
        }
    }

    /// How much each biome favours the ore: deserts hide gold and copper, snow hides iron and diamonds.
    private func affinity(_ biome: Biome) -> Double {
        switch (self, biome) {
        case (.coal, .forest): return 1.6
        case (.coal, .desert): return 0.4
        case (.coal, _): return 1
        case (.copper, .desert): return 1.6
        case (.copper, .snow): return 0.5
        case (.copper, _): return 1
        case (.bronze, .desert), (.bronze, .blossom): return 1.4
        case (.bronze, .snow): return 0.4
        case (.bronze, _): return 0.8
        case (.iron, .snow): return 1.6
        case (.iron, .forest): return 1.3
        case (.iron, .desert): return 0.5
        case (.iron, _): return 0.8
        case (.gold, .desert): return 2.2
        case (.gold, .blossom): return 1
        case (.gold, _): return 0.4
        case (.diamond, .snow): return 2.6
        case (.diamond, .forest): return 0.6
        case (.diamond, _): return 0.25
        }
    }

    /// Chance weight of a vein of this ore at `distance` tiles from home on the given biome.
    func weight(on biome: Biome, distance: CGFloat) -> Double {
        let past = distance - startDistance
        guard past >= 0 else { return 0 }
        return rarity * affinity(biome) * Double(min(1, past / 0.5 + 0.2)) * Double(1 + 0.6 * past)
    }

    var dropAmount: ClosedRange<Int> {
        switch self {
        case .coal: return 2...3
        case .copper: return 1...3
        case .bronze, .iron, .gold: return 1...2
        case .diamond: return 1...1
        }
    }

    var color: UIColor {
        switch self {
        case .coal: return UIColor(red: 0.25, green: 0.24, blue: 0.3, alpha: 1)
        case .copper: return UIColor(red: 0.92, green: 0.52, blue: 0.28, alpha: 1)
        case .bronze: return UIColor(red: 0.8, green: 0.61, blue: 0.32, alpha: 1)
        case .iron: return UIColor(red: 0.9, green: 0.81, blue: 0.75, alpha: 1)
        case .gold: return UIColor(red: 1, green: 0.8, blue: 0.24, alpha: 1)
        case .diamond: return UIColor(red: 0.43, green: 0.92, blue: 1, alpha: 1)
        }
    }
}

enum ResourceKind: Equatable {
    case oak, pine, cherry, palm, snowPine, cactus
    case rock, smallRock, sandRock, smallSandRock, snowRock, smallSnowRock
    case bush, flowers, mushrooms
    case ore(Ore)

    var textureName: String {
        switch self {
        case .oak: return "res_oak"
        case .pine: return "res_pine"
        case .cherry: return "res_cherry"
        case .palm: return "res_palm"
        case .snowPine: return "res_snow_pine"
        case .cactus: return "res_cactus"
        case .rock: return "res_rock"
        case .smallRock: return "res_rock_small"
        case .sandRock: return "res_rock_sand"
        case .smallSandRock: return "res_rock_sand_small"
        case .snowRock: return "res_rock_snow"
        case .smallSnowRock: return "res_rock_snow_small"
        case .bush: return "res_bush"
        case .flowers: return "res_flowers"
        case .mushrooms: return "res_mushrooms"
        case .ore(let ore): return "res_ore_" + ore.rawValue
        }
    }

    var health: Int {
        switch self {
        case .flowers: return 1
        case .bush, .mushrooms, .smallRock, .smallSandRock, .smallSnowRock: return 2
        case .cactus: return 3
        case .oak, .pine, .cherry, .palm, .snowPine, .rock, .sandRock, .snowRock: return 4
        case .ore(let ore): return ore.health
        }
    }

    var isRock: Bool {
        switch self {
        case .rock, .smallRock, .sandRock, .smallSandRock, .snowRock, .smallSnowRock, .ore: return true
        default: return false
        }
    }

    /// Rocks and ores need the pickaxe; everything that grows is cut with the axe.
    var tool: Tool { isRock ? .pickaxe : .axe }

    /// The pickaxe level needed to break it.
    var requiredLevel: Int {
        if case .ore(let ore) = self { return ore.pickaxeLevel }
        return 1
    }

    /// Collision radius around the base of the resource.
    var radius: CGFloat {
        switch self {
        case .flowers: return 0
        case .bush, .mushrooms, .smallRock, .smallSandRock, .smallSnowRock, .cactus: return 5
        case .rock, .sandRock, .snowRock, .ore: return 8
        case .oak, .cherry: return 8
        case .pine, .snowPine, .palm: return 6
        }
    }

    var particleColor: UIColor {
        switch self {
        case .oak, .bush, .cactus, .palm: return UIColor(red: 0.45, green: 0.82, blue: 0.4, alpha: 1)
        case .pine: return UIColor(red: 0.25, green: 0.55, blue: 0.35, alpha: 1)
        case .snowPine, .snowRock, .smallSnowRock: return UIColor(red: 0.92, green: 0.95, blue: 1, alpha: 1)
        case .cherry, .flowers: return UIColor(red: 1, green: 0.65, blue: 0.8, alpha: 1)
        case .rock, .smallRock: return UIColor(red: 0.72, green: 0.72, blue: 0.8, alpha: 1)
        case .sandRock, .smallSandRock: return UIColor(red: 0.9, green: 0.7, blue: 0.48, alpha: 1)
        case .mushrooms: return UIColor(red: 0.95, green: 0.35, blue: 0.38, alpha: 1)
        case .ore(let ore): return ore.color
        }
    }

    /// Coins never drop: they only come from selling to the merchant.
    var drops: [Drop] {
        switch self {
        case .oak, .pine, .cherry, .snowPine: return [Drop(item: .wood, amount: 3...4, chance: 1)]
        case .palm: return [Drop(item: .wood, amount: 2...3, chance: 1), Drop(item: .fruit, amount: 1...1, chance: 0.5)]
        case .cactus: return [Drop(item: .fruit, amount: 1...2, chance: 1)]
        case .rock, .sandRock, .snowRock: return [Drop(item: .stone, amount: 3...4, chance: 1)]
        case .smallRock, .smallSandRock, .smallSnowRock: return [Drop(item: .stone, amount: 1...2, chance: 1)]
        case .bush: return [Drop(item: .berry, amount: 1...2, chance: 1)]
        case .flowers: return [Drop(item: .flower, amount: 1...2, chance: 1)]
        case .mushrooms: return [Drop(item: .mushroom, amount: 1...2, chance: 1)]
        case .ore(let ore): return [Drop(item: ore.item, amount: ore.dropAmount, chance: 1), Drop(item: .stone, amount: 1...1, chance: 0.5)]
        }
    }

    /// The big and small rock of the same ground, so piles mix both sizes.
    var rockPartner: ResourceKind? {
        switch self {
        case .rock: return .smallRock
        case .smallRock: return .rock
        case .sandRock: return .smallSandRock
        case .smallSandRock: return .sandRock
        case .snowRock: return .smallSnowRock
        case .smallSnowRock: return .snowRock
        default: return nil
        }
    }
}

enum Biome: Int, CaseIterable, Codable {
    case meadow = 0, forest, blossom, desert, snow

    var title: String {
        switch self {
        case .meadow: return "Meadow"
        case .forest: return "Forest"
        case .blossom: return "Blossom"
        case .desert: return "Desert"
        case .snow: return "Snow"
        }
    }

    /// What grows on this ground; ore veins are picked separately with `oreWeight`.
    var resources: [(kind: ResourceKind, weight: Int)] {
        switch self {
        case .meadow: return [(.oak, 5), (.rock, 2), (.smallRock, 2), (.bush, 2), (.flowers, 2)]
        case .forest: return [(.pine, 6), (.oak, 1), (.mushrooms, 2), (.bush, 2), (.rock, 2), (.smallRock, 1)]
        case .blossom: return [(.cherry, 5), (.flowers, 3), (.mushrooms, 2), (.rock, 1), (.smallRock, 1), (.bush, 1)]
        case .desert: return [(.palm, 3), (.cactus, 3), (.sandRock, 2), (.smallSandRock, 2)]
        case .snow: return [(.snowPine, 5), (.snowRock, 3), (.smallSnowRock, 2)]
        }
    }

    /// How often a resource turns out to be an ore vein instead, against the weights above.
    var oreWeight: Int {
        switch self {
        case .meadow: return 3
        case .forest: return 3
        case .blossom: return 2
        case .desert: return 5
        case .snow: return 5
        }
    }

    /// Which enemies live here, with weights.
    var enemies: [(kind: EnemyKind, weight: Int)] {
        switch self {
        case .meadow: return [(.slime, 3), (.beetle, 2)]
        case .forest: return [(.beetle, 2), (.shroom, 2), (.bat, 1), (.slime, 1)]
        case .blossom: return [(.shroom, 2), (.slime, 2), (.bat, 1)]
        case .desert: return [(.scorpion, 3), (.slime, 1)]
        case .snow: return [(.golem, 2), (.bat, 2), (.slime, 1)]
        }
    }

    /// Row of the slime sheet with this biome's colour.
    var slimeRow: Int {
        switch self {
        case .meadow: return 0
        case .forest: return 6
        case .blossom: return 1
        case .desert: return 2
        case .snow: return 3
        }
    }

    var slimeColor: UIColor {
        switch self {
        case .meadow: return UIColor(red: 0.47, green: 0.86, blue: 0.43, alpha: 1)
        case .forest: return UIColor(red: 0.24, green: 0.86, blue: 0.82, alpha: 1)
        case .blossom: return UIColor(red: 1, green: 0.55, blue: 0.75, alpha: 1)
        case .desert: return UIColor(red: 1, green: 0.67, blue: 0.31, alpha: 1)
        case .snow: return UIColor(red: 0.43, green: 0.7, blue: 1, alpha: 1)
        }
    }

    /// Colour of the cliffs under this ground.
    var cliff: (CGFloat, CGFloat, CGFloat) {
        switch self {
        case .meadow: return (196, 130, 86)
        case .forest: return (150, 104, 74)
        case .blossom: return (170, 112, 128)
        case .desert: return (222, 150, 90)
        case .snow: return (150, 162, 196)
        }
    }

    var musicName: String { "music_" + String(describing: self) }

    var placeNames: [String] {
        switch self {
        case .meadow: return ["Meadow", "Fields", "Downs", "Green", "Pasture"]
        case .forest: return ["Woods", "Pines", "Thicket", "Forest", "Timberland"]
        case .blossom: return ["Grove", "Gardens", "Petals", "Orchard", "Bloom"]
        case .desert: return ["Dunes", "Sands", "Mesa", "Flats", "Oasis"]
        case .snow: return ["Peaks", "Tundra", "Frost", "Glacier", "Snowfield"]
        }
    }
}

/// The creatures that roam the islands. Each biome has its own mix; all are drawn facing right.
enum EnemyKind: String, CaseIterable {
    case slime, beetle, bat, scorpion, golem, shroom

    var textureName: String { "enemy_" + rawValue }

    var frameSize: CGSize {
        switch self {
        case .slime: return CGSize(width: 26, height: 22)
        case .beetle: return CGSize(width: 30, height: 20)
        case .bat: return CGSize(width: 30, height: 24)
        case .scorpion: return CGSize(width: 34, height: 24)
        case .golem: return CGSize(width: 30, height: 32)
        case .shroom: return CGSize(width: 24, height: 26)
        }
    }

    /// Pixels from the bottom of the frame to the feet.
    var footOffset: CGFloat {
        switch self {
        case .bat: return -6
        case .golem: return 2
        default: return 1.5
        }
    }

    var title: String { rawValue.capitalized }

    var baseHealth: CGFloat {
        switch self {
        case .slime: return 3
        case .beetle: return 4
        case .bat: return 2.5
        case .scorpion: return 4
        case .golem: return 7
        case .shroom: return 3.5
        }
    }

    var speed: CGFloat {
        switch self {
        case .slime: return 62
        case .beetle: return 40
        case .bat: return 58
        case .scorpion: return 52
        case .golem: return 26
        case .shroom: return 44
        }
    }

    /// How close the enemy notices the hero.
    var sight: CGFloat {
        switch self {
        case .golem: return 80
        case .bat: return 130
        default: return 110
        }
    }

    var animationSpeed: CGFloat {
        switch self {
        case .bat: return 14
        case .golem: return 6
        case .slime: return 8
        default: return 10
        }
    }

    var color: UIColor {
        switch self {
        case .slime: return UIColor(red: 0.5, green: 0.88, blue: 0.47, alpha: 1)
        case .beetle: return UIColor(red: 0.36, green: 0.47, blue: 0.8, alpha: 1)
        case .bat: return UIColor(red: 0.5, green: 0.33, blue: 0.6, alpha: 1)
        case .scorpion: return UIColor(red: 0.84, green: 0.48, blue: 0.24, alpha: 1)
        case .golem: return UIColor(red: 0.66, green: 0.88, blue: 1, alpha: 1)
        case .shroom: return UIColor(red: 0.88, green: 0.3, blue: 0.36, alpha: 1)
        }
    }

    var drops: [Drop] {
        switch self {
        case .slime, .beetle, .bat: return [Drop(item: .goo, amount: 1...2, chance: 1)]
        case .scorpion: return [Drop(item: .goo, amount: 1...2, chance: 1), Drop(item: .copper, amount: 1...1, chance: 0.2)]
        case .golem: return [Drop(item: .goo, amount: 1...2, chance: 1), Drop(item: .stone, amount: 2...3, chance: 1), Drop(item: .iron, amount: 1...1, chance: 0.25)]
        case .shroom: return [Drop(item: .goo, amount: 1...1, chance: 1), Drop(item: .mushroom, amount: 1...2, chance: 0.6)]
        }
    }
}

/// Levels of the player: experience comes from defeating enemies, and each level adds health and strength.
enum Progress {
    static let maxLevel = 50

    static func experienceToNext(_ level: Int) -> Int { 10 + level * level * 6 }
    static func maxHealth(_ level: Int) -> Int { 10 + 2 * (level - 1) }
    static func damageBonus(_ level: Int) -> CGFloat { CGFloat(level - 1) * 0.35 }

    static func enemyHealth(_ kind: EnemyKind, level: Int) -> CGFloat { kind.baseHealth * (1 + 0.45 * CGFloat(level - 1)) }
    static func enemyDamage(level: Int) -> Int { 1 + level / 2 }
    static func enemyExperience(level: Int) -> Int { 3 + level * 2 }
}

enum Tool: String, CaseIterable, Identifiable {
    case pickaxe, axe, sword

    static let maxLevel = 3
    var id: String { rawValue }
    var title: String { rawValue.capitalized }
    var index: Int { Tool.allCases.firstIndex(of: self) ?? 0 }

    func textureName(level: Int) -> String { "tool_\(rawValue)_\(min(max(level, 1), Tool.maxLevel) - 1)" }

    /// Materials the forge needs to raise the tool from `level` to `level + 1`.
    func upgradeCost(from level: Int) -> [ItemAmount] {
        switch (self, level) {
        case (.pickaxe, 1): return [ItemAmount(item: .wood, amount: 10), ItemAmount(item: .stone, amount: 15), ItemAmount(item: .coal, amount: 4), ItemAmount(item: .copper, amount: 4)]
        case (.pickaxe, 2): return [ItemAmount(item: .stone, amount: 20), ItemAmount(item: .bronze, amount: 5), ItemAmount(item: .iron, amount: 6), ItemAmount(item: .gold, amount: 2)]
        case (.axe, 1): return [ItemAmount(item: .wood, amount: 15), ItemAmount(item: .stone, amount: 8), ItemAmount(item: .copper, amount: 4)]
        case (.axe, 2): return [ItemAmount(item: .wood, amount: 25), ItemAmount(item: .iron, amount: 5), ItemAmount(item: .gold, amount: 2)]
        case (.sword, 1): return [ItemAmount(item: .goo, amount: 6), ItemAmount(item: .coal, amount: 3), ItemAmount(item: .copper, amount: 5)]
        case (.sword, 2): return [ItemAmount(item: .goo, amount: 10), ItemAmount(item: .iron, amount: 6), ItemAmount(item: .diamond, amount: 1)]
        default: return []
        }
    }
}

struct ItemAmount: Hashable {
    let item: ItemKind
    let amount: Int
}

/// What the merchant pays for a bundle of materials. Selling is the only way to earn coins.
struct SellOffer: Hashable {
    let item: ItemKind
    let amount: Int
    let coins: Int

    static let all: [SellOffer] = [
        SellOffer(item: .wood, amount: 5, coins: 2),
        SellOffer(item: .stone, amount: 5, coins: 2),
        SellOffer(item: .flower, amount: 3, coins: 2),
        SellOffer(item: .berry, amount: 3, coins: 1),
        SellOffer(item: .mushroom, amount: 2, coins: 2),
        SellOffer(item: .fruit, amount: 2, coins: 2),
        SellOffer(item: .goo, amount: 2, coins: 3),
        SellOffer(item: .coal, amount: 2, coins: 3),
        SellOffer(item: .copper, amount: 2, coins: 4),
        SellOffer(item: .bronze, amount: 1, coins: 4),
        SellOffer(item: .iron, amount: 1, coins: 6),
        SellOffer(item: .gold, amount: 1, coins: 10),
        SellOffer(item: .diamond, amount: 1, coins: 25),
    ]
}

struct LandTile {
    let name: String
    let biome: Biome
    let ring: Int
    let tier: Int
    let price: Int
    let slimeCount: Int

    /// Land is bought with coins, but only once the player is strong enough for it.
    var requiredLevel: Int { 1 + tier }
    /// Enemies here are around this level.
    var enemyLevel: ClosedRange<Int> { (1 + tier)...(2 + tier) }
}

/// Water that stays water inside the tiles: ponds, lakes and bays.
struct Lake {
    let center: CGPoint
    let radius: CGFloat
}

/// A small, fast random generator that gives the same numbers for the same seed on every device.
struct SeededRandom {
    private var state: UInt64

    init(seed: UInt64) { state = seed }

    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return z ^ (z >> 31)
    }

    /// A number in 0..<1.
    mutating func unit() -> CGFloat { CGFloat(Double(next() >> 11) / Double(1 << 53)) }

    mutating func range(_ low: CGFloat, _ high: CGFloat) -> CGFloat { low + (high - low) * unit() }

    mutating func int(_ range: ClosedRange<Int>) -> Int {
        range.lowerBound + Int(next() % UInt64(range.count))
    }

    mutating func shuffled<T>(_ items: [T]) -> [T] {
        var result = items
        guard result.count > 1 else { return result }
        for i in stride(from: result.count - 1, to: 0, by: -1) {
            result.swapAt(i, int(0...i))
        }
        return result
    }

    /// Turns any text into a seed: the same text always gives the same world.
    static func hash(_ text: String) -> UInt64 {
        var hash: UInt64 = 0xCBF2_9CE4_8422_2325
        for byte in text.trimmingCharacters(in: .whitespaces).lowercased().utf8 {
            hash ^= UInt64(byte)
            hash = hash &* 0x100_0000_01B3
        }
        return hash
    }
}

/// Nineteen pointy-top hexagonal tiles of land that join edge to edge: the home tile, a ring of six
/// and an outer ring of twelve. Biomes, names, prices and lakes come from the save's seed, so the
/// same seed always builds the same map. Each tile has a short code (#1 to #19) shown on the map.
enum World {
    static let radius: CGFloat = 200
    static let spacing: CGFloat = sqrt(3) * radius
    static let apothem: CGFloat = radius * sqrt(3) / 2
    static let resourceCap = 26

    /// Axial coordinates of every tile: home, then the inner ring, then the outer ring.
    static let coords: [(q: Int, r: Int)] = {
        var result = [(q: 0, r: 0)]
        let directions = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]
        for ring in 1...2 {
            var q = directions[4].0 * ring
            var r = directions[4].1 * ring
            for side in 0..<6 {
                for _ in 0..<ring {
                    result.append((q: q, r: r))
                    q += directions[side].0
                    r += directions[side].1
                }
            }
        }
        return result
    }()

    static var tileCount: Int { coords.count }

    static private(set) var tiles: [LandTile] = []
    static private(set) var lakes: [Lake] = []
    /// Where this world samples the shared ground and border textures, so each seed looks different.
    static private(set) var textureOffset = (x: 0, y: 0)

    static func ring(of tile: Int) -> Int { tile == 0 ? 0 : (tile <= 6 ? 1 : 2) }

    static func code(of tile: Int) -> String { "#\(tile + 1)" }
    static func label(of tile: Int) -> String { "\(code(of: tile)) \(tiles[tile].name)" }

    static func center(of tile: Int) -> CGPoint {
        let c = coords[tile]
        return CGPoint(x: spacing * (CGFloat(c.q) + CGFloat(c.r) / 2), y: spacing * sqrt(3) / 2 * CGFloat(c.r))
    }

    /// True when the point lies on the tile, at least `inset` away from its edge.
    static func isInside(_ point: CGPoint, tile: Int, inset: CGFloat) -> Bool {
        let c = center(of: tile)
        let x = abs(point.x - c.x)
        let y = abs(point.y - c.y)
        let r = radius - inset * 2 / sqrt(3)
        return x <= apothem - inset && y + x / sqrt(3) <= r
    }

    static func tile(at point: CGPoint) -> Int? {
        (0..<tileCount).first { isInside(point, tile: $0, inset: 0) }
    }

    static func neighbors(of tile: Int) -> [Int] {
        let p = center(of: tile)
        return (0..<tileCount).filter { other in
            guard other != tile else { return false }
            let q = center(of: other)
            return abs(hypot(p.x - q.x, p.y - q.y) - spacing) < 1
        }
    }

    /// Distance from home in tiles (1 = the middle of the inner ring).
    static func distanceFromHome(_ point: CGPoint) -> CGFloat {
        hypot(point.x, point.y) / spacing
    }

    /// Distance from a point to the edge shared by two neighbouring tiles.
    static func distance(from point: CGPoint, toEdgeBetween a: Int, and b: Int) -> CGFloat {
        let p = center(of: a)
        let q = center(of: b)
        let mid = CGPoint(x: (p.x + q.x) / 2, y: (p.y + q.y) / 2)
        let length = hypot(q.x - p.x, q.y - p.y)
        let along = CGVector(dx: -(q.y - p.y) / length, dy: (q.x - p.x) / length)
        let rx = point.x - mid.x
        let ry = point.y - mid.y
        let t = max(-radius / 2, min(radius / 2, rx * along.dx + ry * along.dy))
        return hypot(rx - along.dx * t, ry - along.dy * t)
    }

    private static let adjectives = [
        "Sunny", "Misty", "Quiet", "Golden", "Old", "Windy", "Silver", "Hidden", "Amber", "Far", "Lonely", "Bright",
        "Shady", "Crystal", "Red", "Wild", "Hollow", "Echo", "Mossy", "Copper", "Whisper", "Ember", "Azure", "Rusty",
    ]

    /// Builds the map of a seed: which biome each tile has, its name, price and danger, and its lakes.
    static func generate(seed text: String) {
        var random = SeededRandom(seed: SeededRandom.hash(text))
        textureOffset = (x: random.int(0...511), y: random.int(0...511))

        // Biomes come in patches: every tile takes the biome of the nearest of a few scattered biome
        // centres, and home is always a meadow.
        var centers: [(point: CGPoint, biome: Biome)] = [(.zero, .meadow)]
        let kinds = random.shuffled([Biome.forest, .blossom, .desert, .snow]) + [Biome.allCases[random.int(0...4)]]
        let start = random.range(0, 2 * .pi)
        for (k, biome) in kinds.enumerated() {
            let angle = start + CGFloat(k) * 2 * .pi / CGFloat(kinds.count) + random.range(-0.4, 0.4)
            let distance = spacing * random.range(1.1, 2.4)
            centers.append((CGPoint(x: cos(angle) * distance, y: sin(angle) * distance), biome))
        }

        var names = Set<String>()
        var result: [LandTile] = []
        for tile in 0..<tileCount {
            let tileRing = ring(of: tile)
            let p = center(of: tile)
            let biome: Biome = tile == 0 ? .meadow : centers.min { hypot($0.point.x - p.x, $0.point.y - p.y) < hypot($1.point.x - p.x, $1.point.y - p.y) }!.biome
            var name = "Home Meadow"
            if tile > 0 {
                repeat {
                    name = adjectives[random.int(0...(adjectives.count - 1))] + " " + biome.placeNames[random.int(0...(biome.placeNames.count - 1))]
                } while names.contains(name)
            }
            names.insert(name)
            let price: Int
            let tier: Int
            switch tileRing {
            case 0: price = 0; tier = 0
            case 1: price = 10 + random.int(0...3) * 5; tier = 1 + random.int(0...1)
            default: price = 40 + random.int(0...6) * 10; tier = 3 + random.int(0...2)
            }
            result.append(LandTile(name: name, biome: biome, ring: tileRing, tier: tier, price: price, slimeCount: 2 + tileRing + random.int(0...1)))
        }
        tiles = result

        // Lakes inside tiles, bays along the outer coast, and maybe a pond at home away from the camp.
        var water: [Lake] = []
        for tile in 0..<tileCount {
            let c = center(of: tile)
            if tile == 0 {
                if random.unit() < 0.5 {
                    let angle = random.range(0, 2 * .pi)
                    let d = random.range(118, 132)
                    water.append(Lake(center: CGPoint(x: cos(angle) * d, y: sin(angle) * d * 0.8), radius: random.range(14, 20)))
                }
                continue
            }
            if random.unit() < 0.45 {
                let angle = random.range(0, 2 * .pi)
                let d = random.range(0, apothem * 0.5)
                water.append(Lake(center: CGPoint(x: c.x + cos(angle) * d, y: c.y + sin(angle) * d), radius: random.range(18, 50)))
            }
            if ring(of: tile) == 2, random.unit() < 0.5 {
                let outward = atan2(c.y, c.x) + random.range(-0.5, 0.5)
                water.append(Lake(center: CGPoint(x: c.x + cos(outward) * radius * 0.95, y: c.y + sin(outward) * radius * 0.95),
                                  radius: random.range(45, 80)))
            }
        }
        lakes = water
    }
}

enum Art {
    private static var cache: [String: SKTexture] = [:]

    static func texture(_ name: String) -> SKTexture {
        if let texture = cache[name] { return texture }
        let texture = SKTexture(imageNamed: name)
        texture.filteringMode = .nearest
        cache[name] = texture
        return texture
    }

    /// Stores a picture made in code (like the player's tinted character) under a name.
    static func register(_ image: CGImage, as name: String) {
        let texture = SKTexture(cgImage: image)
        texture.filteringMode = .nearest
        cache[name] = texture
    }

    /// Frames of a sprite sheet, read left to right on one row (row 0 is the top of the image).
    static func frames(_ name: String, frameWidth: CGFloat, frameHeight: CGFloat, row: Int = 0) -> [SKTexture] {
        let sheet = texture(name)
        let size = sheet.size()
        let columns = Int(size.width / frameWidth)
        let w = frameWidth / size.width
        let h = frameHeight / size.height
        let y = 1 - CGFloat(row + 1) * h
        return (0..<columns).map { column -> SKTexture in
            let frame = SKTexture(rect: CGRect(x: CGFloat(column) * w, y: y, width: w, height: h), in: sheet)
            frame.filteringMode = .nearest
            return frame
        }
    }
}
