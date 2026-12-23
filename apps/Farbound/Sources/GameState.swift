import SwiftUI

struct UnlockOffer: Equatable {
    let tile: Int
    let price: Int
    let level: Int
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
    case inventory, shop, forge, map, options
}

/// Things the hidden debug menu asks the scene to do.
enum DebugAction {
    case unlockAll, killEnemies, teleportHome
    /// Unlocks every tile up to this ring (1 = inner ring, 2 = outer ring).
    case unlockRing(Int)
    /// Unlocks every tile whose tier is at most this value.
    case unlockTier(Int)
    case spawnEnemies(Int)
}

/// Everything the SwiftUI interface shows, shared with the SpriteKit scene.
final class GameState: ObservableObject {
    static let potionPrice = 6
    static let potionHealing = 8
    static let berryHealing = 3

    @Published var health = 10
    @Published private(set) var level = 1
    @Published private(set) var experience = 0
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
    @Published var orientationMode = Orientation.mode
    /// A short line shown over the game for a moment, like a hint about a pickaxe that is too weak.
    @Published var toast: String?
    /// Recent pickups shown under the minimap; the same item picked again soon adds to its line.
    @Published private(set) var pickups: [Pickup] = []

    /// The progress as it would be without any debug help. Made the first time a debug tool is used; from
    /// then on normal play changes both this and the live progress, and only this one is ever saved.
    private var clean: CleanProgress?

    // Debug switches.
    @Published var godMode = false
    @Published var fastWalk = false

    var maxHealth: Int { Progress.maxHealth(level) }
    var experienceToNext: Int { Progress.experienceToNext(level) }

    /// Set by the scene; called when the player taps Unlock.
    var onUnlock: ((Int) -> Void)?
    /// Set by the scene; plays the level-up celebration.
    var onLevelUp: (() -> Void)?
    /// Set by the scene; runs a debug command.
    var onDebug: ((DebugAction) -> Void)?
    /// Set by the game session: saves right away (after buying land, or when quitting).
    var onSave: (() -> Void)?
    /// Set by the game session: saves and goes back to the title screen.
    var onQuit: (() -> Void)?

    init(save: SaveGame) {
        level = min(max(save.level ?? 1, 1), Progress.maxLevel)
        experience = max(0, save.experience ?? 0)
        health = min(maxHealth, max(1, save.health ?? maxHealth))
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
        let progress = clean ?? CleanProgress(level: level, experience: experience, inventory: inventory, toolLevels: toolLevels, unlockedTiles: unlockedTiles)
        save.health = min(health, Progress.maxHealth(progress.level))
        save.level = progress.level
        save.experience = progress.experience
        save.inventory = Dictionary(uniqueKeysWithValues: progress.inventory.map { ($0.key.rawValue, $0.value) })
        save.tools = Dictionary(uniqueKeysWithValues: progress.toolLevels.map { ($0.key.rawValue, $0.value) })
        save.unlocked = progress.unlockedTiles.sorted()
        // Standing on an island that only debug opened would leave the hero in the sea: start at home instead.
        let onOwnLand = World.tile(at: heroPosition).map { progress.unlockedTiles.contains($0) } ?? false
        let position = onOwnLand ? heroPosition : GameScene.spawn
        save.heroX = Double(position.x)
        save.heroY = Double(position.y)
        save.updated = Date()
    }

    /// Starts keeping the debug-free progress apart. Every debug tool calls this before it changes anything.
    func beginDebug() {
        guard clean == nil else { return }
        clean = CleanProgress(level: level, experience: experience, inventory: inventory, toolLevels: toolLevels, unlockedTiles: unlockedTiles)
    }

    /// Records an island bought in normal play.
    func noteBought(_ tile: Int) {
        clean?.unlockedTiles.insert(tile)
    }

    // MARK: Options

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

    func setOrientation(_ mode: OrientationMode) {
        orientationMode = mode
        Orientation.apply(mode)
        SoundBank.shared.play(.open, pitchJitter: 0)
    }

    func show(_ message: String) {
        toast = message
        let shown = message
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.8) { [weak self] in
            if self?.toast == shown { self?.toast = nil }
        }
    }

    /// Adds a line (or grows the line of the same item) to the pickup list, which fades after a moment.
    func notePickup(_ item: ItemKind, _ amount: Int) {
        if let index = pickups.firstIndex(where: { $0.item == item }) {
            pickups[index].amount += amount
            pickups[index].stamp = Date()
        } else {
            pickups.append(Pickup(item: item, amount: amount, stamp: Date()))
            if pickups.count > 5 { pickups.removeFirst() }
        }
        let stamp = pickups.last { $0.item == item }?.stamp
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.6) { [weak self] in
            self?.pickups.removeAll { $0.item == item && $0.stamp == stamp }
        }
    }

    // MARK: Items

    func count(_ item: ItemKind) -> Int { inventory[item] ?? 0 }
    func level(of tool: Tool) -> Int { toolLevels[tool] ?? 1 }

    func add(_ item: ItemKind, _ amount: Int = 1) {
        inventory[item] = count(item) + amount
        clean?.inventory[item, default: 0] += amount
    }

    private func debugGive(_ item: ItemKind, _ amount: Int) {
        beginDebug()
        inventory[item] = count(item) + amount
    }

    func has(_ cost: [ItemAmount]) -> Bool {
        cost.allSatisfy { count($0.item) >= $0.amount }
    }

    private func take(_ cost: [ItemAmount]) -> Bool {
        guard has(cost) else { return false }
        for price in cost {
            inventory[price.item] = count(price.item) - price.amount
            if let have = clean?.inventory[price.item] { clean?.inventory[price.item] = max(0, have - price.amount) }
        }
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

    // MARK: Experience

    func gainExperience(_ amount: Int) {
        if var progress = clean {
            _ = GameState.grow(&progress.level, &progress.experience, by: amount)
            clean = progress
        }
        addExperience(amount)
    }

    private func addExperience(_ amount: Int) {
        if GameState.grow(&level, &experience, by: amount) {
            health = maxHealth
            onLevelUp?()
        }
    }

    /// Adds experience to a level and its bar; true when the level went up.
    private static func grow(_ level: inout Int, _ experience: inout Int, by amount: Int) -> Bool {
        guard level < Progress.maxLevel else { return false }
        experience += amount
        var leveled = false
        while experience >= Progress.experienceToNext(level), level < Progress.maxLevel {
            experience -= Progress.experienceToNext(level)
            level += 1
            leveled = true
        }
        return leveled
    }

    // MARK: Land

    func canAfford(_ price: Int) -> Bool { count(.coin) >= price }

    func spendCoins(_ price: Int) -> Bool {
        take([ItemAmount(item: .coin, amount: price)])
    }

    func requestUnlock() {
        guard let offer = offer else { return }
        if level < offer.level {
            show("Reach level \(offer.level) to settle here")
            SoundBank.shared.play(.deny)
        } else if canAfford(offer.price) {
            onUnlock?(offer.tile)
        } else {
            show("You need \(offer.price) coins")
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

    /// Sells `bundles` bundles of the offer (or as many as the player has, when nil).
    func sell(_ offer: SellOffer, bundles: Int? = 1) {
        let possible = count(offer.item) / offer.amount
        let selling = min(possible, bundles ?? possible)
        guard selling > 0, take([ItemAmount(item: offer.item, amount: offer.amount * selling)]) else {
            SoundBank.shared.play(.deny)
            return
        }
        add(.coin, offer.coins * selling)
        SoundBank.shared.play(.coin, pitchJitter: 0)
    }

    // MARK: Forge

    func upgrade(_ tool: Tool) {
        let current = level(of: tool)
        guard current < Tool.maxLevel, take(tool.upgradeCost(from: current)) else {
            SoundBank.shared.play(.deny)
            return
        }
        toolLevels[tool] = current + 1
        if let cleanLevel = clean?.toolLevels[tool] { clean?.toolLevels[tool] = min(Tool.maxLevel, cleanLevel + 1) }
        SoundBank.shared.play(.unlock, pitchJitter: 0)
    }

    // MARK: Healing

    func use(_ item: ItemKind) {
        let healing: Int
        switch item {
        case .berry: healing = GameState.berryHealing
        case .potion: healing = GameState.potionHealing
        default: return
        }
        guard count(item) > 0, health < maxHealth, !isDown else {
            SoundBank.shared.play(.deny)
            return
        }
        inventory[item] = count(item) - 1
        if let have = clean?.inventory[item] { clean?.inventory[item] = max(0, have - 1) }
        health = min(maxHealth, health + healing)
        SoundBank.shared.play(item == .potion ? .heal : .eat, pitchJitter: 0)
    }

    // MARK: Debug (never saved: see `clean`)

    func debugAddCoins(_ amount: Int) { debugGive(.coin, amount) }

    /// Jumps straight to a level, up or down, with an empty experience bar.
    func debugSetLevel(_ target: Int) {
        beginDebug()
        level = min(max(target, 1), Progress.maxLevel)
        experience = 0
        health = maxHealth
        SoundBank.shared.play(.unlock, pitchJitter: 0)
    }

    func debugAddExperience(_ amount: Int) {
        beginDebug()
        addExperience(amount)
    }

    func debugAdd(_ item: ItemKind, _ amount: Int) {
        debugGive(item, amount)
        SoundBank.shared.play(.pickup, pitchJitter: 0)
    }

    func debugSetTool(_ tool: Tool, level toolLevel: Int) {
        beginDebug()
        toolLevels[tool] = min(max(toolLevel, 1), Tool.maxLevel)
    }

    func debugAddAllItems() {
        for item in ItemKind.allCases where item != .coin { debugGive(item, 50) }
        SoundBank.shared.play(.pickup, pitchJitter: 0)
    }

    func debugHeal() {
        beginDebug()
        health = maxHealth
    }

    func debugReset() {
        beginDebug()
        level = 1
        experience = 0
        health = maxHealth
        toolLevels = [.pickaxe: 1, .axe: 1, .sword: 1]
    }
}

/// Level, items, tools and islands: what a save keeps.
private struct CleanProgress {
    var level: Int
    var experience: Int
    var inventory: [ItemKind: Int]
    var toolLevels: [Tool: Int]
    var unlockedTiles: Set<Int>

}

struct Pickup: Identifiable, Equatable {
    let id = UUID()
    let item: ItemKind
    var amount: Int
    var stamp: Date
}
