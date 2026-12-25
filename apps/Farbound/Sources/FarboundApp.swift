import SpriteKit
import SwiftUI

@main
struct FarboundApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate

    init() {
        PixelStyle.registerFont()
    }

    var body: some Scene {
        WindowGroup {
            RotatingHost(content: RootView())
                .ignoresSafeArea()
                .onAppear { Orientation.apply(Orientation.mode) }
        }
    }
}

struct GameView: View {
    let session: GameSession
    @ObservedObject private var state: GameState

    init(session: GameSession) {
        self.session = session
        _state = ObservedObject(wrappedValue: session.state)
    }

    var body: some View {
        ZStack {
            PixelStyle.sky.ignoresSafeArea()
            GameSpriteView(scene: session.scene, isPaused: state.panel != nil).ignoresSafeArea()
            HUDView(state: state)
        }
    }
}

/// Hosts the scene in one SKView that lives as long as the game, so turning the device never swaps
/// the view, loses the pause state or leaves a touch stuck.
struct GameSpriteView: UIViewRepresentable {
    let scene: SKScene
    let isPaused: Bool

    func makeUIView(context: Context) -> SKView {
        let view = SKView()
        view.ignoresSiblingOrder = true
        view.isMultipleTouchEnabled = false
        view.presentScene(scene)
        return view
    }

    func updateUIView(_ view: SKView, context: Context) {
        if view.scene !== scene { view.presentScene(scene) }
        view.isPaused = isPaused
        scene.isPaused = isPaused
    }
}

struct HUDView: View {
    @ObservedObject var state: GameState

    var body: some View {
        ZStack {
            VStack(spacing: 0) {
                HStack(alignment: .top) {
                    HStack(alignment: .top, spacing: 8) {
                        HealthBar(state: state)
                        IconButton(image: "ui_bag") { state.open(.inventory) }
                    }
                    Spacer()
                    VStack(alignment: .trailing, spacing: 6) {
                        HStack(alignment: .top, spacing: 6) {
                            IconButton(image: "ui_gear") { state.open(.options) }
                            MiniMap(state: state)
                        }
                        CoinChip(amount: state.count(.coin))
                        PickupFeed(pickups: state.pickups)
                    }
                }
                Spacer()
                if let toast = state.toast {
                    PixelText(toast, size: 13)
                        .padding(.horizontal, 12)
                        .padding(.vertical, 8)
                        .background(Bevel.panel.opacity(0.92))
                        .padding(.bottom, 8)
                        .transition(.move(edge: .bottom).combined(with: .opacity))
                        .allowsHitTesting(false)
                }
                if state.panel == nil {
                    if let offer = state.offer {
                        UnlockCard(offer: offer, state: state)
                            .transition(.move(edge: .bottom).combined(with: .opacity))
                    } else if let station = state.station {
                        StationButton(station: station) {
                            state.open(station == .shop ? .shop : .forge)
                        }
                        .transition(.move(edge: .bottom).combined(with: .opacity))
                    }
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 12)

            if state.isDown {
                PixelText("Knocked out!", size: 36)
                    .transition(.scale.combined(with: .opacity))
                    .allowsHitTesting(false)
            }

            if let panel = state.panel {
                Group {
                    switch panel {
                    case .inventory: InventoryPanel(state: state)
                    case .shop: ShopPanel(state: state)
                    case .forge: ForgePanel(state: state)
                    case .map: MapPanel(state: state)
                    case .options: OptionsPanel(state: state)
                    }
                }
                .transition(.scale(scale: 0.94).combined(with: .opacity))
            }
        }
        .animation(.spring(response: 0.25, dampingFraction: 0.7), value: state.offer)
        .animation(.spring(response: 0.25, dampingFraction: 0.8), value: state.panel)
        .animation(.spring(response: 0.25, dampingFraction: 0.7), value: state.station)
        .animation(.easeOut(duration: 0.2), value: state.toast)
        .animation(.easeOut(duration: 0.25), value: state.isDown)
    }
}

/// What was just picked up, one line per item, under the minimap.
struct PickupFeed: View {
    let pickups: [Pickup]

    var body: some View {
        VStack(alignment: .trailing, spacing: 4) {
            ForEach(pickups) { pickup in
                HStack(spacing: 6) {
                    PixelText("+\(pickup.amount) \(pickup.item.title)", size: 11)
                    PixelImage(name: pickup.item.textureName, height: 16)
                }
                .padding(.horizontal, 8)
                .frame(height: 26)
                .background(Bevel.panel.opacity(0.9))
                .transition(.move(edge: .trailing).combined(with: .opacity))
            }
        }
        .animation(.spring(response: 0.3, dampingFraction: 0.8), value: pickups)
        .allowsHitTesting(false)
    }
}

struct IconButton: View {
    let image: String
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            PixelImage(name: image, height: 24)
                .frame(width: 40, height: 40)
        }
        .buttonStyle(PixelButtonStyle())
    }
}

/// A tall bar of health beside a level badge with the experience still needed for the next level.
struct HealthBar: View {
    @ObservedObject var state: GameState
    private let height: CGFloat = 110

    var body: some View {
        let fraction = CGFloat(state.health) / CGFloat(max(1, state.maxHealth))
        let progress = CGFloat(state.experience) / CGFloat(max(1, state.experienceToNext))
        HStack(alignment: .top, spacing: 8) {
            ZStack(alignment: .bottom) {
                Bevel.slot
                Rectangle()
                    .fill(LinearGradient(colors: [PixelStyle.health, Color(red: 0.62, green: 0.18, blue: 0.26)], startPoint: .leading, endPoint: .trailing))
                    .frame(width: 12, height: max(0, (height - 8) * fraction))
                    .overlay(Rectangle().fill(Color.white.opacity(0.35)).frame(width: 3).padding(.leading, 2), alignment: .leading)
                    .padding(.bottom, 4)
                    .animation(.spring(response: 0.3, dampingFraction: 0.6), value: state.health)
            }
            .frame(width: 20, height: height)
            VStack(alignment: .leading, spacing: 5) {
                PixelText("Lv \(state.level)", size: 15)
                PixelText("\(state.health)/\(state.maxHealth)", size: 10)
                ZStack(alignment: .leading) {
                    Bevel.slot.frame(width: 64, height: 10)
                    Rectangle()
                        .fill(PixelStyle.experience)
                        .frame(width: max(0, 58 * progress), height: 4)
                        .padding(.leading, 3)
                        .animation(.easeOut(duration: 0.3), value: state.experience)
                }
                PixelText("XP \(state.experience)/\(state.experienceToNext)", size: 8)
            }
        }
        .allowsHitTesting(false)
    }
}

struct CoinChip: View {
    let amount: Int

    var body: some View {
        HStack(spacing: 6) {
            PixelImage(name: "item_coin", height: 18)
            PixelText("\(amount)", size: 14)
        }
        .padding(.horizontal, 10)
        .frame(height: 40)
        .background(Bevel.panel)
        .allowsHitTesting(false)
    }
}

struct UnlockCard: View {
    let offer: UnlockOffer
    @ObservedObject var state: GameState

    var body: some View {
        let affordable = state.canAfford(offer.price)
        let strong = state.level >= offer.level
        HStack(spacing: 10) {
            PixelImage(name: "ui_lock", height: 26)
            VStack(alignment: .leading, spacing: 6) {
                // What lies beyond stays a surprise until it is bought.
                PixelText("\(World.code(of: offer.tile)) Unknown land", size: 13)
                HStack(spacing: 8) {
                    PixelText("Lv \(offer.level)", size: 13, color: strong ? PixelStyle.ink : PixelStyle.warn)
                    PixelImage(name: ItemKind.coin.textureName, height: 14)
                    PixelText("\(offer.price)", size: 13, color: affordable ? PixelStyle.ink : PixelStyle.warn)
                }
            }
            PixelButton(title: "Unlock", kind: .accent, enabled: affordable && strong, height: 36, size: 13) {
                state.requestUnlock()
            }
        }
        .padding(.leading, 12)
        .padding(.trailing, 8)
        .padding(.vertical, 10)
        .background(Bevel.panel)
    }
}

struct StationButton: View {
    let station: Station
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 10) {
                PixelImage(name: station == .shop ? "item_potion" : Tool.pickaxe.textureName(level: 1), height: 24)
                PixelText(station.title, size: 16)
            }
            .padding(.horizontal, 22)
            .frame(height: 46)
        }
        .buttonStyle(PixelButtonStyle(kind: .accent))
    }
}

/// The shared panel with a title and a close button that every menu uses. It fits any screen and scrolls when needed.
struct PanelFrame<Content: View>: View {
    let title: String
    @ObservedObject var state: GameState
    var onTitleTap: (() -> Void)?
    let content: Content

    init(title: String, state: GameState, onTitleTap: (() -> Void)? = nil, @ViewBuilder content: () -> Content) {
        self.title = title
        self.state = state
        self.onTitleTap = onTitleTap
        self.content = content()
    }

    var body: some View {
        GeometryReader { geometry in
            ZStack {
                Color.black.opacity(0.45)
                    .ignoresSafeArea()
                    .onTapGesture { state.closePanel() }
                VStack(spacing: 12) {
                    HStack(spacing: 12) {
                        PixelText(title, size: 20)
                            .onTapGesture { onTitleTap?() }
                        Spacer()
                        CoinChip(amount: state.count(.coin)).scaleEffect(0.85)
                        PixelButton(title: "X", width: 38, height: 34, action: state.closePanel)
                    }
                    ScrollView(showsIndicators: false) {
                        content.frame(width: min(geometry.size.width - 24, 560) - 32)
                    }
                }
                .padding(16)
                .frame(width: min(geometry.size.width - 24, 560))
                .frame(maxHeight: geometry.size.height - 24)
                .fixedSize(horizontal: false, vertical: true)
                .background(Bevel.panel)
            }
            .frame(width: geometry.size.width, height: geometry.size.height)
        }
    }
}

struct CostChips: View {
    let cost: [ItemAmount]
    @ObservedObject var state: GameState

    var body: some View {
        HStack(spacing: 8) {
            ForEach(cost, id: \.self) { price in
                HStack(spacing: 3) {
                    PixelImage(name: price.item.textureName, height: 16)
                    PixelText("\(price.amount)", size: 12, color: state.count(price.item) >= price.amount ? PixelStyle.ink : PixelStyle.warn)
                }
            }
        }
    }
}

struct InventoryPanel: View {
    @ObservedObject var state: GameState
    private let columns = [GridItem(.adaptive(minimum: 52, maximum: 52), spacing: 6)]

    var body: some View {
        let owned = ItemKind.allCases.filter { state.count($0) > 0 }
        PanelFrame(title: "Backpack", state: state) {
            VStack(spacing: 10) {
                LazyVGrid(columns: columns, spacing: 6) {
                    ForEach(0..<max(16, owned.count), id: \.self) { index in
                        if index < owned.count {
                            ItemSlot(item: owned[index], amount: state.count(owned[index])) {
                                state.use(owned[index])
                            }
                        } else {
                            Bevel.slot.frame(width: 52, height: 52)
                        }
                    }
                }
                PixelText("Tap a berry or a potion to heal", size: 11)
            }
        }
    }
}

/// Sounds, music, screen orientation and leaving the game. Tapping the title five times opens the debug tools.
/// Categories shown as tabs in the options panel.
enum OptionsTab: String, CaseIterable {
    case audio = "Audio"
    case display = "Display"
    case game = "Game"
    case debug = "Debug"
}

/// Options split into tabs. Tapping the title five times reveals the Debug tab until the panel closes.
struct OptionsPanel: View {
    @ObservedObject var state: GameState
    @State private var tab: OptionsTab = .audio
    @State private var taps = 0
    @State private var debugUnlocked = false

    private var tabs: [OptionsTab] {
        OptionsTab.allCases.filter { $0 != .debug || debugUnlocked }
    }

    var body: some View {
        PanelFrame(title: "Options", state: state, onTitleTap: titleTapped) {
            VStack(spacing: 12) {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 5) {
                        ForEach(tabs, id: \.self) { item in
                            PixelButton(title: item.rawValue, kind: item == tab ? .accent : .normal, width: 70, height: 32, size: 11) {
                                tab = item
                            }
                        }
                    }
                    .frame(maxWidth: .infinity)
                }
                switch tab {
                case .audio:
                    VStack(spacing: 10) {
                        PixelButton(title: state.effectsMuted ? "Sounds: Off" : "Sounds: On", width: 240, height: 38, size: 14, action: state.toggleEffects)
                        PixelButton(title: state.musicMuted ? "Music: Off" : "Music: On", width: 240, height: 38, size: 14, action: state.toggleMusic)
                    }
                case .display:
                    VStack(spacing: 8) {
                        PixelText("Screen", size: 13, color: Color(white: 0.85))
                        HStack(spacing: 6) {
                            ForEach(OrientationMode.allCases, id: \.self) { mode in
                                PixelButton(title: mode.title, kind: state.orientationMode == mode ? .accent : .normal, width: 92, height: 34, size: 11) {
                                    state.setOrientation(mode)
                                }
                            }
                        }
                        PixelText(state.orientationMode == .automatic ? "Turns with your device" : "Stays fixed", size: 10, color: Color(white: 0.7))
                    }
                case .game:
                    PixelButton(title: "Save & quit", kind: .danger, width: 240, height: 38, size: 14) {
                        state.panel = nil
                        state.onQuit?()
                    }
                case .debug:
                    DebugTools(state: state)
                }
            }
            .padding(.vertical, 4)
        }
    }

    private func titleTapped() {
        taps += 1
        guard taps >= 5 else { return }
        taps = 0
        if !debugUnlocked {
            debugUnlocked = true
            state.show("Debug tab shown")
        }
        tab = .debug
    }
}

/// Groups of tools inside the Debug tab.
enum DebugSection: String, CaseIterable {
    case player = "Player"
    case items = "Items"
    case world = "World"
    case enemies = "Enemies"
}

/// Hidden tools to try everything quickly, with amounts you can pick to test in-between states.
struct DebugTools: View {
    @ObservedObject var state: GameState
    @ObservedObject private var rotation = RotationReport.shared
    @State private var section: DebugSection = .player
    @State private var targetLevel = 5
    @State private var experienceAmount = 50
    @State private var coinAmount = 100
    @State private var itemIndex = 0
    @State private var itemAmount = 10
    @State private var ring = 1
    @State private var tier = 1
    @State private var enemyCount = 5

    private var items: [ItemKind] { ItemKind.allCases.filter { $0 != .coin } }

    var body: some View {
        VStack(spacing: 10) {
            HStack(spacing: 4) {
                ForEach(DebugSection.allCases, id: \.self) { item in
                    PixelButton(title: item.rawValue, kind: item == section ? .accent : .normal, width: 68, height: 28, size: 10) {
                        section = item
                    }
                }
            }
            VStack(spacing: 8) {
                switch section {
                case .player: playerTools
                case .items: itemTools
                case .world: worldTools
                case .enemies: enemyTools
                }
            }
            .padding(10)
            .frame(maxWidth: .infinity)
            .background(Bevel.slot)
        }
    }

    private var playerTools: some View {
        Group {
            PixelText("Level \(state.level)  -  XP \(state.experience)/\(state.experienceToNext)", size: 12, color: Color(white: 0.85))
            DebugStepper(label: "Level", value: $targetLevel, range: 1...Progress.maxLevel, steps: [1, 5])
            debugButton("Set level \(targetLevel)") { state.debugSetLevel(targetLevel) }
            DebugStepper(label: "XP", value: $experienceAmount, range: 10...5000, steps: [10, 100])
            debugButton("Give \(experienceAmount) XP") { state.debugAddExperience(experienceAmount) }
            HStack(spacing: 6) {
                debugButton("Full health", half: true) { state.debugHeal() }
                debugButton(state.godMode ? "God mode: On" : "God mode: Off", half: true) { state.godMode.toggle() }
            }
            HStack(spacing: 6) {
                debugButton(state.fastWalk ? "Fast walk: On" : "Fast walk: Off", half: true) { state.fastWalk.toggle() }
                debugButton("Go home", half: true) { state.onDebug?(.teleportHome) }
            }
            debugButton("Reset level & tools", kind: .danger) { state.debugReset() }
        }
    }

    private var itemTools: some View {
        Group {
            DebugStepper(label: "Coins", value: $coinAmount, range: 10...100000, steps: [100, 1000])
            debugButton("Give \(coinAmount) coins") { state.debugAddCoins(coinAmount) }
            let item = items[min(itemIndex, items.count - 1)]
            HStack(spacing: 8) {
                PixelButton(title: "<", width: 34, height: 30, size: 13) { itemIndex = (itemIndex + items.count - 1) % items.count }
                PixelImage(name: item.textureName, height: 24)
                PixelText("\(item.title) (\(state.count(item)))", size: 11)
                    .frame(width: 140)
                PixelButton(title: ">", width: 34, height: 30, size: 13) { itemIndex = (itemIndex + 1) % items.count }
            }
            DebugStepper(label: "Amount", value: $itemAmount, range: 1...999, steps: [1, 10])
            debugButton("Give \(itemAmount) \(item.title)") { state.debugAdd(item, itemAmount) }
            debugButton("50 of every item") { state.debugAddAllItems() }
            ForEach(Tool.allCases, id: \.self) { tool in
                HStack(spacing: 6) {
                    PixelImage(name: tool.textureName(level: state.level(of: tool)), height: 22)
                    PixelText(tool.rawValue.capitalized, size: 11).frame(width: 60, alignment: .leading)
                    ForEach(1...Tool.maxLevel, id: \.self) { toolLevel in
                        PixelButton(title: "Lv\(toolLevel)", kind: state.level(of: tool) == toolLevel ? .accent : .normal, width: 46, height: 28, size: 11) {
                            state.debugSetTool(tool, level: toolLevel)
                        }
                    }
                }
            }
        }
    }

    private var worldTools: some View {
        Group {
            PixelText("Islands owned: \(state.unlockedTiles.count)/\(World.tileCount)", size: 12, color: Color(white: 0.85))
            DebugStepper(label: "Ring", value: $ring, range: 1...2, steps: [1])
            debugButton("Unlock up to ring \(ring)") { state.onDebug?(.unlockRing(ring)) }
            DebugStepper(label: "Tier", value: $tier, range: 1...5, steps: [1])
            debugButton("Unlock up to tier \(tier)") { state.onDebug?(.unlockTier(tier)) }
            PixelText("Tier \(tier) islands need level \(1 + tier)", size: 10, color: Color(white: 0.75))
            debugButton("Unlock all islands") { state.onDebug?(.unlockAll) }
            PixelText("Screen turning", size: 12, color: Color(white: 0.85))
            VStack(alignment: .leading, spacing: 3) {
                ForEach(rotation.lines, id: \.self) { line in
                    PixelText(line, size: 9, color: Color(white: 0.75))
                }
            }
        }
    }

    private var enemyTools: some View {
        Group {
            DebugStepper(label: "Enemies", value: $enemyCount, range: 1...30, steps: [1, 5])
            debugButton("Spawn \(enemyCount) here") { state.onDebug?(.spawnEnemies(enemyCount)) }
            debugButton("Defeat all enemies") { state.onDebug?(.killEnemies) }
        }
    }

    /// Half-width buttons go two to a row and still fit a phone held upright.
    private func debugButton(_ title: String, kind: PixelButtonKind = .normal, half: Bool = false, action: @escaping () -> Void) -> some View {
        PixelButton(title: title, kind: kind, width: half ? 136 : 200, height: 32, size: half ? 11 : 12) {
            action()
            SoundBank.shared.play(.open, pitchJitter: 0)
        }
    }
}

/// Picks a number with minus and plus buttons for each step size.
struct DebugStepper: View {
    let label: String
    @Binding var value: Int
    let range: ClosedRange<Int>
    let steps: [Int]

    var body: some View {
        HStack(spacing: 4) {
            PixelText(label, size: 11, color: Color(white: 0.8)).frame(width: 52, alignment: .leading)
            ForEach(steps.reversed(), id: \.self) { step in
                PixelButton(title: "-\(step)", width: 38, height: 28, size: 10) { change(-step) }
            }
            PixelText("\(value)", size: 13).frame(width: 50)
            ForEach(steps, id: \.self) { step in
                PixelButton(title: "+\(step)", width: 38, height: 28, size: 10) { change(step) }
            }
        }
    }

    private func change(_ delta: Int) {
        value = min(max(value + delta, range.lowerBound), range.upperBound)
    }
}

/// The merchant sells potions and buys materials: the only way to earn coins.
struct ShopPanel: View {
    @ObservedObject var state: GameState

    var body: some View {
        PanelFrame(title: "Shop", state: state) {
            VStack(spacing: 6) {
                HStack(spacing: 10) {
                    PixelImage(name: ItemKind.potion.textureName, height: 26)
                    VStack(alignment: .leading, spacing: 4) {
                        PixelText("Potion", size: 14)
                        PixelText("Heals \(GameState.potionHealing)  -  you have \(state.count(.potion))", size: 10, color: Color(white: 0.8))
                    }
                    Spacer()
                    CostChips(cost: [ItemAmount(item: .coin, amount: GameState.potionPrice)], state: state)
                    PixelButton(title: "Buy", kind: .accent, enabled: state.canAfford(GameState.potionPrice), width: 70, height: 32, size: 13, action: state.buyPotion)
                }
                .padding(10)
                .background(Bevel.slot)
                ForEach(SellOffer.all, id: \.self) { offer in
                    SellRow(offer: offer, state: state)
                }
            }
        }
    }
}

/// One line of the shop: how many you have, and buttons to sell one bundle or everything.
struct SellRow: View {
    let offer: SellOffer
    @ObservedObject var state: GameState

    var body: some View {
        let have = state.count(offer.item)
        let bundles = have / offer.amount
        // Buttons under the name, so the row fits a phone held upright.
        HStack(alignment: .top, spacing: 10) {
            PixelImage(name: offer.item.textureName, height: 22)
                .frame(width: 26)
            VStack(alignment: .leading, spacing: 6) {
                PixelText(offer.item.title, size: 13)
                PixelText("You have \(have)  -  \(offer.amount) for \(offer.coins)c", size: 10, color: Color(white: 0.8))
                HStack(spacing: 8) {
                    PixelButton(title: "Sell \(offer.amount) +\(offer.coins)", enabled: bundles > 0, width: 104, height: 32, size: 11) {
                        state.sell(offer, bundles: 1)
                    }
                    PixelButton(title: bundles > 0 ? "All \(bundles * offer.amount) +\(bundles * offer.coins)" : "Sell all",
                                kind: .accent, enabled: bundles > 0, width: 118, height: 32, size: 11) {
                        state.sell(offer, bundles: nil)
                    }
                }
            }
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 10)
        .padding(.vertical, 6)
        .background(Bevel.slot)
        .opacity(have > 0 ? 1 : 0.6)
    }
}

/// The anvil raises a tool one level at a time; each level hits harder and better pickaxes break tougher ores.
struct ForgePanel: View {
    @ObservedObject var state: GameState

    var body: some View {
        PanelFrame(title: "Forge", state: state) {
            VStack(spacing: 6) {
                ForEach(Tool.allCases) { tool in
                    let level = state.level(of: tool)
                    let maxed = level >= Tool.maxLevel
                    let cost = tool.upgradeCost(from: level)
                    VStack(alignment: .leading, spacing: 8) {
                        HStack(spacing: 12) {
                            PixelImage(name: tool.textureName(level: level), height: 30)
                            VStack(alignment: .leading, spacing: 4) {
                                PixelText(tool.title, size: 14)
                                PixelText("Level \(level)", size: 10, color: Color(white: 0.8))
                            }
                            Spacer()
                            if maxed {
                                PixelText("Max level", size: 13)
                            } else {
                                PixelButton(title: "Upgrade", kind: .accent, enabled: state.has(cost), height: 32, size: 12) {
                                    state.upgrade(tool)
                                }
                            }
                        }
                        if !maxed { CostChips(cost: cost, state: state) }
                    }
                    .padding(10)
                    .background(Bevel.slot)
                }
            }
        }
    }
}

struct ItemSlot: View {
    let item: ItemKind
    let amount: Int
    let onTap: () -> Void

    var body: some View {
        Button(action: onTap) {
            ZStack(alignment: .bottomTrailing) {
                PixelImage(name: item.textureName, height: 30)
                    .frame(width: 52, height: 52)
                PixelText("\(amount)", size: 12)
                    .padding(.horizontal, 5)
                    .padding(.bottom, 4)
            }
            .background(Bevel.slot)
        }
        .buttonStyle(.plain)
        .accessibilityLabel("\(item.title): \(amount)")
    }
}

// MARK: - Maps

/// Converts between world points and pixels of the land picture (world 0,0 is its centre).
enum MapGeometry {
    static let size = CGSize(width: LandRenderer.width, height: LandRenderer.height)

    static func pixel(_ point: CGPoint) -> CGPoint {
        CGPoint(x: point.x + size.width / 2, y: size.height / 2 - point.y)
    }

    static func hexagon(tile: Int, scale: CGFloat) -> Path {
        let c = pixel(World.center(of: tile))
        return Path { path in
            for k in 0..<6 {
                let angle = CGFloat.pi / 2 + CGFloat(k) * .pi / 3
                let p = CGPoint(x: (c.x + cos(angle) * World.radius) * scale, y: (c.y - sin(angle) * World.radius) * scale)
                if k == 0 { path.move(to: p) } else { path.addLine(to: p) }
            }
            path.closeSubpath()
        }
    }
}

/// The whole map drawn at a given scale: land, outlines of land still for sale, tile codes and the hero.
struct MapCanvas: View {
    @ObservedObject var state: GameState
    let scale: CGFloat
    let showsNames: Bool

    var body: some View {
        let size = CGSize(width: MapGeometry.size.width * scale, height: MapGeometry.size.height * scale)
        ZStack(alignment: .topLeading) {
            PixelStyle.sky
            if let image = state.mapImage {
                Image(uiImage: image)
                    .interpolation(.none)
                    .resizable()
                    .frame(width: size.width, height: size.height)
            }
            ForEach(0..<World.tileCount, id: \.self) { tile in
                if !state.unlockedTiles.contains(tile) {
                    MapGeometry.hexagon(tile: tile, scale: scale)
                        .stroke(Color.white.opacity(0.7), style: StrokeStyle(lineWidth: max(1, 4 * scale), dash: [5, 4]))
                }
            }
            ForEach(showsNames ? Array(0..<World.tileCount) : [], id: \.self) { tile in
                let c = MapGeometry.pixel(World.center(of: tile))
                let owned = state.unlockedTiles.contains(tile)
                let forSale = !owned && World.neighbors(of: tile).contains { state.unlockedTiles.contains($0) }
                VStack(spacing: 3) {
                    PixelText(World.code(of: tile), size: showsNames ? 14 : 7, shadow: showsNames)
                    if showsNames, owned {
                        PixelText(World.tiles[tile].name, size: 10)
                    }
                    if showsNames, forSale {
                        PixelText("???", size: 10)
                        HStack(spacing: 3) {
                            PixelImage(name: ItemKind.coin.textureName, height: 10)
                            PixelText("\(World.tiles[tile].price)", size: 10)
                        }
                    }
                }
                .position(x: c.x * scale, y: c.y * scale)
            }
            let hero = MapGeometry.pixel(state.heroPosition)
            Rectangle()
                .fill(Color.white)
                .frame(width: showsNames ? 10 : 6, height: showsNames ? 10 : 6)
                .overlay(Rectangle().stroke(Color.black, lineWidth: 2))
                .position(x: hero.x * scale, y: hero.y * scale)
        }
        .frame(width: size.width, height: size.height)
    }
}

/// A small map of the whole archipelago in the corner; tap it to open the big one.
struct MiniMap: View {
    @ObservedObject var state: GameState
    private let width: CGFloat = 92

    var body: some View {
        let scale = width / MapGeometry.size.width
        VStack(alignment: .trailing, spacing: 4) {
            Button {
                state.open(.map)
            } label: {
                MapCanvas(state: state, scale: scale, showsNames: false)
                    .padding(3)
                    .background(PixelStyle.border)
            }
            .buttonStyle(.plain)
            if let tile = state.currentTile {
                PixelText(World.label(of: tile), size: 9)
                    .allowsHitTesting(false)
            }
        }
    }
}

/// The big map: pinch with two fingers to zoom, drag to look around, double-tap to reset.
struct MapPanel: View {
    @ObservedObject var state: GameState
    @State private var zoom: CGFloat = 1
    @State private var pinch: CGFloat = 1
    @State private var offset = CGSize.zero
    @State private var drag = CGSize.zero

    var body: some View {
        GeometryReader { geometry in
            let fit = min(geometry.size.width / MapGeometry.size.width, geometry.size.height / MapGeometry.size.height) * 0.92
            let scale = min(6, max(1, zoom * pinch))
            ZStack {
                Color.black.opacity(0.6).ignoresSafeArea()
                MapCanvas(state: state, scale: fit, showsNames: true)
                    .padding(3)
                    .background(Color.black)
                    .scaleEffect(scale)
                    .offset(x: offset.width + drag.width, y: offset.height + drag.height)
                    .gesture(
                        MagnificationGesture()
                            .onChanged { pinch = $0 }
                            .onEnded { value in
                                zoom = min(6, max(1, zoom * value))
                                pinch = 1
                            }
                            .simultaneously(with: DragGesture()
                                .onChanged { drag = $0.translation }
                                .onEnded { value in
                                    offset.width += value.translation.width
                                    offset.height += value.translation.height
                                    drag = .zero
                                })
                    )
                    .onTapGesture(count: 2) {
                        withAnimation(.easeOut(duration: 0.25)) {
                            zoom = 1
                            offset = .zero
                        }
                    }
                VStack {
                    HStack {
                        Spacer()
                        PixelButton(title: "X", width: 42, height: 40, action: state.closePanel)
                    }
                    Spacer()
                }
                .padding(18)
            }
            .frame(width: geometry.size.width, height: geometry.size.height)
        }
        .ignoresSafeArea()
    }
}
