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
            RootView()
                .onAppear { Orientation.apply(landscape: Orientation.prefersLandscape) }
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
            SpriteView(scene: session.scene, isPaused: state.panel != nil).ignoresSafeArea()
            HUDView(state: state)
        }
    }
}

struct HUDView: View {
    @ObservedObject var state: GameState

    var body: some View {
        ZStack {
            VStack(spacing: 0) {
                HStack(alignment: .top) {
                    HealthBar(state: state)
                    Spacer()
                    VStack(alignment: .trailing, spacing: 6) {
                        MiniMap(state: state)
                        HStack(spacing: 6) {
                            CoinChip(amount: state.count(.coin))
                            IconButton(image: "ui_bag") { state.open(.inventory) }
                            IconButton(image: "ui_gear") { state.open(.options) }
                        }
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
        HStack(spacing: 14) {
            PixelImage(name: "ui_lock", height: 30)
            VStack(alignment: .leading, spacing: 6) {
                // What lies beyond stays a surprise until it is bought.
                PixelText("\(World.code(of: offer.tile)) Unknown land", size: 15)
                HStack(spacing: 8) {
                    PixelText("Lv \(offer.level)", size: 13, color: strong ? PixelStyle.ink : PixelStyle.warn)
                    PixelImage(name: ItemKind.coin.textureName, height: 14)
                    PixelText("\(offer.price)", size: 13, color: affordable ? PixelStyle.ink : PixelStyle.warn)
                }
            }
            PixelButton(title: "Unlock", kind: .accent, enabled: affordable && strong, height: 38) {
                state.requestUnlock()
            }
        }
        .padding(.leading, 16)
        .padding(.trailing, 10)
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
                        content.frame(maxWidth: .infinity)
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

/// Options split into tabs. Tapping the title five times reveals the Debug tab for good.
struct OptionsPanel: View {
    @ObservedObject var state: GameState
    @State private var tab: OptionsTab = .audio
    @State private var taps = 0
    @AppStorage("debugUnlocked") private var debugUnlocked = false

    private var tabs: [OptionsTab] {
        OptionsTab.allCases.filter { $0 != .debug || debugUnlocked }
    }

    var body: some View {
        PanelFrame(title: "Options", state: state, onTitleTap: titleTapped) {
            VStack(spacing: 12) {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 6) {
                        ForEach(tabs, id: \.self) { item in
                            PixelButton(title: item.rawValue, kind: item == tab ? .accent : .normal, width: 104, height: 32, size: 13) {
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
                    PixelButton(title: state.landscape ? "Screen: Landscape" : "Screen: Portrait", width: 240, height: 38, size: 14, action: state.toggleOrientation)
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
            state.show("Debug tab unlocked")
        }
        tab = .debug
    }
}

/// Hidden tools to try everything quickly.
struct DebugTools: View {
    @ObservedObject var state: GameState
    private let columns = [GridItem(.adaptive(minimum: 160), spacing: 8)]

    var body: some View {
        LazyVGrid(columns: columns, spacing: 8) {
            debugButton("+100 coins") { state.debugAddCoins(100) }
            debugButton("+10000 coins") { state.debugAddCoins(10000) }
            debugButton("+1 level") { state.debugLevelUp(1) }
            debugButton("+10 levels") { state.debugLevelUp(10) }
            debugButton("50 of every item") { state.debugAddAllItems() }
            debugButton("Max tools") { state.debugMaxTools() }
            debugButton("Unlock all islands") { state.onDebug?(.unlockAll) }
            debugButton("Full health") { state.debugHeal() }
            debugButton(state.godMode ? "God mode: On" : "God mode: Off") { state.godMode.toggle() }
            debugButton(state.fastWalk ? "Fast walk: On" : "Fast walk: Off") { state.fastWalk.toggle() }
            debugButton("Defeat all enemies") { state.onDebug?(.killEnemies) }
            debugButton("Spawn 5 enemies") { state.onDebug?(.spawnEnemies) }
            debugButton("Go home") { state.onDebug?(.teleportHome) }
            debugButton("Reset level & tools") { state.debugReset() }
        }
    }

    private func debugButton(_ title: String, action: @escaping () -> Void) -> some View {
        PixelButton(title: title, width: 160, height: 34, size: 12) {
            action()
            SoundBank.shared.play(.open, pitchJitter: 0)
        }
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
        HStack(spacing: 10) {
            PixelImage(name: offer.item.textureName, height: 22)
                .frame(width: 26)
            VStack(alignment: .leading, spacing: 4) {
                PixelText(offer.item.title, size: 13)
                PixelText("You have \(have)  -  \(offer.amount) for \(offer.coins)c", size: 10, color: Color(white: 0.8))
            }
            Spacer(minLength: 4)
            PixelButton(title: "Sell \(offer.amount) +\(offer.coins)", enabled: bundles > 0, width: 104, height: 32, size: 11) {
                state.sell(offer, bundles: 1)
            }
            PixelButton(title: bundles > 0 ? "All \(bundles * offer.amount) +\(bundles * offer.coins)" : "Sell all",
                        kind: .accent, enabled: bundles > 0, width: 118, height: 32, size: 11) {
                state.sell(offer, bundles: nil)
            }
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
