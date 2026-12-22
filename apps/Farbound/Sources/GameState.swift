import SwiftUI

struct UnlockOffer: Equatable {
    let tile: Int
    let name: String
    let price: Int
}

enum Station: Equatable {
    case shop, forge

    var title: String {
        switch self {
        case .shop: return "Shop"
        case .forge: return "Forge"
        }
    }
}

enum Panel: Equatable {
    case inventory, shop, forge, map
}

/// Everything the SwiftUI interface shows, shared with the SpriteKit scene.
final class GameState: ObservableObject {
    static let potionPrice = 6
    static let potionHealing = 2

    let maxHearts = 5
    @Published var hearts = 5
    @Published private(set) var inventory: [ItemKind: Int] = [:]
    @Published private(set) var toolLevels: [Tool: Int] = [.pickaxe: 1, .axe: 1, .sword: 1]
    @Published var offer: UnlockOffer?
    @Published var station: Station?
    @Published var panel: Panel?
    @Published var isDown = false
    @Published var mapImage: UIImage?
    @Published var unlockedTiles: Set<Int> = [0]
    @Published var heroPosition = CGPoint.zero
    @Published var currentTile: Int? = 0

    @Published var effectsMuted = SoundBank.shared.effectsMuted
    @Published var musicMuted = SoundBank.shared.musicMuted
    /// A short line shown over the game for a moment, like a hint about a pickaxe that is too weak.
    @Published var toast: String?

    /// Set by the scene; called when the player taps Unlock.
    var onUnlock: ((Int) -> Void)?
    /// Set by the game session: saves right away (after buying land, or when quitting).
    var onSave: (() -> Void)?
    /// Set by the game session: saves and goes back to the title screen.
    var onQuit: (() -> Void)?

    init(save: SaveGame) {
        hearts = max(1, min(maxHearts, save.hearts))
        for (key, value) in save.inventory {
            if let item = ItemKind(rawValue: key) { inventory[item] = value }
        }
        for (key, value) in save.tools {
            if let tool = Tool(rawValue: key) { toolLevels[tool] = min(max(value, 1), Tool.maxLevel) }
        }
        unlockedTiles = Set(save.unlocked.filter { $0 >= 0 && $0 < World.tileCount }).union([0])
        heroPosition = CGPoint(x: save.heroX, y: save.heroY)
    }

    /// Copies the progress into a save.
    func write(into save: inout SaveGame) {
        save.hearts = hearts
        save.inventory = Dictionary(uniqueKeysWithValues: inventory.map { ($0.key.rawValue, $0.value) })
        save.tools = Dictionary(uniqueKeysWithValues: toolLevels.map { ($0.key.rawValue, $0.value) })
        save.unlocked = unlockedTiles.sorted()
        save.heroX = Double(heroPosition.x)
        save.heroY = Double(heroPosition.y)
        save.updated = Date()
    }

    func toggleEffects() {
        SoundBank.shared.effectsMuted.toggle()
        effectsMuted = SoundBank.shared.effectsMuted
        SoundBank.shared.play(.open, pitchJitter: 0)
    }

    func toggleMusic() {
        SoundBank.shared.musicMuted.toggle()
        musicMuted = SoundBank.shared.musicMuted
        SoundBank.shared.play(.open, pitchJitter: 0)
    }

    func show(_ message: String) {
        toast = message
        let shown = message
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.8) { [weak self] in
            if self?.toast == shown { self?.toast = nil }
        }
    }

    func count(_ item: ItemKind) -> Int { inventory[item] ?? 0 }
    func level(of tool: Tool) -> Int { toolLevels[tool] ?? 1 }

    func add(_ item: ItemKind, _ amount: Int = 1) {
        inventory[item] = count(item) + amount
    }

    func has(_ cost: [ItemAmount]) -> Bool {
        cost.allSatisfy { count($0.item) >= $0.amount }
    }

    private func take(_ cost: [ItemAmount]) -> Bool {
        guard has(cost) else { return false }
        for price in cost { inventory[price.item] = count(price.item) - price.amount }
        return true
    }

    func open(_ panel: Panel) {
        SoundBank.shared.play(.open, pitchJitter: 0)
        self.panel = panel
    }

    func closePanel() {
        SoundBank.shared.play(.close, pitchJitter: 0)
        panel = nil
    }

    // MARK: Land

    /// Land is bought with coins only.
    func canAfford(_ price: Int) -> Bool { count(.coin) >= price }

    func spendCoins(_ price: Int) -> Bool {
        take([ItemAmount(item: .coin, amount: price)])
    }

    func requestUnlock() {
        guard let offer = offer else { return }
        if canAfford(offer.price) {
            onUnlock?(offer.tile)
        } else {
            SoundBank.shared.play(.deny)
        }
    }

    // MARK: Shop

    func buyPotion() {
        if take([ItemAmount(item: .coin, amount: GameState.potionPrice)]) {
            add(.potion)
            SoundBank.shared.play(.coin, pitchJitter: 0)
        } else {
            SoundBank.shared.play(.deny)
        }
    }

    func sell(_ offer: SellOffer) {
        if take([ItemAmount(item: offer.item, amount: offer.amount)]) {
            add(.coin, offer.coins)
            SoundBank.shared.play(.coin, pitchJitter: 0)
        } else {
            SoundBank.shared.play(.deny)
        }
    }

    // MARK: Forge

    func upgrade(_ tool: Tool) {
        let current = level(of: tool)
        guard current < Tool.maxLevel, take(tool.upgradeCost(from: current)) else {
            SoundBank.shared.play(.deny)
            return
        }
        toolLevels[tool] = current + 1
        SoundBank.shared.play(.unlock, pitchJitter: 0)
    }

    // MARK: Healing

    /// Berries heal one heart, potions two.
    func use(_ item: ItemKind) {
        let healing: Int
        switch item {
        case .berry: healing = 1
        case .potion: healing = GameState.potionHealing
        default: return
        }
        guard count(item) > 0, hearts < maxHearts, !isDown else {
            SoundBank.shared.play(.deny)
            return
        }
        inventory[item] = count(item) - 1
        hearts = min(maxHearts, hearts + healing)
        SoundBank.shared.play(item == .potion ? .heal : .eat, pitchJitter: 0)
    }
}
