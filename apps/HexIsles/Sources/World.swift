import SpriteKit
import UIKit

enum ItemKind: String, CaseIterable, Identifiable {
    case coin, wood, stone, berry, flower, gold, goo, fruit, ice, mushroom, crystal, shell

    var id: String { rawValue }
    var textureName: String { "item_" + rawValue }

    var title: String {
        switch self {
        case .coin: return "Coins"
        case .wood: return "Wood"
        case .stone: return "Stone"
        case .berry: return "Berries"
        case .flower: return "Flowers"
        case .gold: return "Gold"
        case .goo: return "Slime goo"
        case .fruit: return "Cactus fruit"
        case .ice: return "Ice"
        case .mushroom: return "Mushrooms"
        case .crystal: return "Crystals"
        case .shell: return "Shells"
        }
    }
}

struct ItemCost: Hashable {
    let item: ItemKind
    let amount: Int
}

struct Drop {
    let item: ItemKind
    let amount: ClosedRange<Int>
    let chance: CGFloat
}

enum ResourceKind {
    case tree, pinkTree, orangeTree, pine, palm, cactus, rock, sandRock, goldOre, crystal, bush, flowers, mushrooms, ice, shell

    var textureName: String {
        switch self {
        case .tree: return "res_tree"
        case .pinkTree: return "res_tree_pink"
        case .orangeTree: return "res_tree_orange"
        case .pine: return "res_pine"
        case .palm: return "res_palm"
        case .cactus: return "res_cactus"
        case .rock: return "res_rock"
        case .sandRock: return "res_rock_sand"
        case .goldOre: return "res_gold_ore"
        case .crystal: return "res_crystal"
        case .bush: return "res_bush"
        case .flowers: return "res_flowers"
        case .mushrooms: return "res_mushrooms"
        case .ice: return "res_ice"
        case .shell: return "res_shell"
        }
    }

    var health: Int {
        switch self {
        case .flowers, .shell: return 1
        case .bush, .mushrooms: return 2
        case .tree, .pinkTree, .orangeTree, .pine, .palm, .cactus: return 3
        case .rock, .sandRock, .ice: return 4
        case .crystal: return 5
        case .goldOre: return 6
        }
    }

    var isMineral: Bool {
        switch self {
        case .rock, .sandRock, .goldOre, .crystal, .ice: return true
        default: return false
        }
    }

    /// Collision radius around the base of the resource.
    var radius: CGFloat {
        switch self {
        case .flowers, .shell: return 0
        case .bush, .mushrooms: return 5
        default: return 6
        }
    }

    var particleColor: UIColor {
        switch self {
        case .tree, .pine, .palm, .bush, .cactus: return UIColor(red: 0.45, green: 0.82, blue: 0.4, alpha: 1)
        case .pinkTree, .flowers: return UIColor(red: 1, green: 0.65, blue: 0.8, alpha: 1)
        case .orangeTree: return UIColor(red: 1, green: 0.6, blue: 0.28, alpha: 1)
        case .rock: return UIColor(red: 0.72, green: 0.72, blue: 0.8, alpha: 1)
        case .sandRock: return UIColor(red: 0.9, green: 0.7, blue: 0.48, alpha: 1)
        case .goldOre: return UIColor(red: 1, green: 0.82, blue: 0.25, alpha: 1)
        case .crystal: return UIColor(red: 0.78, green: 0.58, blue: 1, alpha: 1)
        case .mushrooms: return UIColor(red: 0.95, green: 0.35, blue: 0.38, alpha: 1)
        case .ice: return UIColor(red: 0.75, green: 0.9, blue: 1, alpha: 1)
        case .shell: return UIColor(red: 1, green: 0.78, blue: 0.7, alpha: 1)
        }
    }

    var drops: [Drop] {
        switch self {
        case .tree, .pinkTree, .orangeTree, .pine: return [Drop(item: .wood, amount: 2...3, chance: 1)]
        case .palm: return [Drop(item: .wood, amount: 2...2, chance: 1), Drop(item: .coin, amount: 1...1, chance: 0.3)]
        case .cactus: return [Drop(item: .fruit, amount: 1...2, chance: 1)]
        case .rock, .sandRock: return [Drop(item: .stone, amount: 2...3, chance: 1), Drop(item: .coin, amount: 1...1, chance: 0.35)]
        case .goldOre: return [Drop(item: .gold, amount: 1...2, chance: 1), Drop(item: .coin, amount: 2...3, chance: 1)]
        case .crystal: return [Drop(item: .crystal, amount: 1...2, chance: 1), Drop(item: .coin, amount: 1...2, chance: 0.6)]
        case .bush: return [Drop(item: .berry, amount: 1...2, chance: 1)]
        case .flowers: return [Drop(item: .flower, amount: 1...2, chance: 1)]
        case .mushrooms: return [Drop(item: .mushroom, amount: 1...2, chance: 1)]
        case .ice: return [Drop(item: .ice, amount: 1...2, chance: 1), Drop(item: .coin, amount: 1...1, chance: 0.3)]
        case .shell: return [Drop(item: .shell, amount: 1...1, chance: 1), Drop(item: .coin, amount: 1...1, chance: 0.5)]
        }
    }
}

struct Biome {
    let name: String
    let resources: [(kind: ResourceKind, weight: Int)]
    let resourceCap: Int
    let slimeCount: Int
    let slimeTier: Int
    let cost: [ItemCost]
}

/// Seven pointy-top hexagonal islands: the home island in the middle and six around it.
enum World {
    static let radius: CGFloat = 108
    static let gap: CGFloat = 30
    static let spacing: CGFloat = sqrt(3) * radius + gap
    static let apothem: CGFloat = radius * sqrt(3) / 2

    static let biomes: [Biome] = [
        Biome(name: "Home Isle",
              resources: [(.tree, 3), (.rock, 3), (.bush, 2), (.flowers, 1), (.goldOre, 1)],
              resourceCap: 11, slimeCount: 2, slimeTier: 0, cost: []),
        Biome(name: "Blossom Isle",
              resources: [(.pinkTree, 3), (.flowers, 3), (.rock, 2), (.bush, 1)],
              resourceCap: 10, slimeCount: 2, slimeTier: 1,
              cost: [ItemCost(item: .coin, amount: 5), ItemCost(item: .wood, amount: 6)]),
        Biome(name: "Sunny Dunes",
              resources: [(.cactus, 3), (.sandRock, 3), (.goldOre, 2)],
              resourceCap: 10, slimeCount: 3, slimeTier: 2,
              cost: [ItemCost(item: .coin, amount: 10), ItemCost(item: .stone, amount: 8)]),
        Biome(name: "Frost Isle",
              resources: [(.pine, 3), (.ice, 3), (.rock, 1)],
              resourceCap: 10, slimeCount: 3, slimeTier: 3,
              cost: [ItemCost(item: .coin, amount: 20), ItemCost(item: .wood, amount: 12), ItemCost(item: .goo, amount: 4)]),
        Biome(name: "Maple Isle",
              resources: [(.orangeTree, 3), (.mushrooms, 3), (.bush, 2)],
              resourceCap: 10, slimeCount: 3, slimeTier: 2,
              cost: [ItemCost(item: .coin, amount: 12), ItemCost(item: .flower, amount: 5), ItemCost(item: .berry, amount: 3)]),
        Biome(name: "Crystal Isle",
              resources: [(.crystal, 4), (.rock, 2), (.goldOre, 1)],
              resourceCap: 10, slimeCount: 4, slimeTier: 5,
              cost: [ItemCost(item: .coin, amount: 35), ItemCost(item: .gold, amount: 4), ItemCost(item: .ice, amount: 4)]),
        Biome(name: "Coco Isle",
              resources: [(.palm, 3), (.shell, 3), (.rock, 1)],
              resourceCap: 10, slimeCount: 3, slimeTier: 4,
              cost: [ItemCost(item: .coin, amount: 25), ItemCost(item: .fruit, amount: 4), ItemCost(item: .mushroom, amount: 3)]),
    ]

    static var islandCount: Int { biomes.count }

    static func center(of island: Int) -> CGPoint {
        guard island > 0 else { return .zero }
        let angle = CGFloat(island - 1) * .pi / 3
        return CGPoint(x: cos(angle) * spacing, y: sin(angle) * spacing)
    }

    /// True when the point lies on the top of the island, at least `inset` away from its edge.
    static func isInside(_ point: CGPoint, island: Int, inset: CGFloat) -> Bool {
        let c = center(of: island)
        let x = abs(point.x - c.x)
        let y = abs(point.y - c.y)
        let r = radius - inset * 2 / sqrt(3)
        return x <= apothem - inset && y + x / sqrt(3) <= r
    }

    static func areNeighbors(_ a: Int, _ b: Int) -> Bool {
        guard a != b else { return false }
        let p = center(of: a)
        let q = center(of: b)
        return abs(hypot(p.x - q.x, p.y - q.y) - spacing) < 1
    }

    static func neighbors(of island: Int) -> [Int] {
        (0..<islandCount).filter { areNeighbors(island, $0) }
    }

    /// The middle of the edge of `island` that faces `other`.
    static func edgeMidpoint(of island: Int, toward other: Int) -> CGPoint {
        let p = center(of: island)
        let q = center(of: other)
        let t = apothem / spacing
        return CGPoint(x: p.x + (q.x - p.x) * t, y: p.y + (q.y - p.y) * t)
    }

    /// The middles of all six edges of an island, where bridges may land.
    static func edgeMidpoints(of island: Int) -> [CGPoint] {
        let c = center(of: island)
        return (0..<6).map { k in
            let angle = CGFloat(k) * .pi / 3
            return CGPoint(x: c.x + cos(angle) * apothem, y: c.y + sin(angle) * apothem)
        }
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
