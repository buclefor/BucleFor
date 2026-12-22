import SpriteKit
import SwiftUI

@main
struct FarboundApp: App {
    init() {
        PixelStyle.registerFont()
    }

    var body: some Scene {
        WindowGroup {
            RootView()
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
                    VStack(alignment: .leading, spacing: 8) {
                        HeartsView(hearts: state.hearts, maxHearts: state.maxHearts)
                        MiniMap(state: state)
                    }
                    Spacer()
                    HStack(spacing: 10) {
                        CoinChip(amount: state.count(.coin))
                        Button {
                            state.open(.inventory)
                        } label: {
                            PixelImage(name: "ui_bag", height: 28)
                                .frame(width: 46, height: 46)
                        }
                        .buttonStyle(PixelButtonStyle())
                    }
                }
                Spacer()
                if let toast = state.toast {
                    PixelText(toast, size: 13)
                        .padding(.horizontal, 12)
                        .padding(.vertical, 8)
                        .background(Bevel(fill: Color(white: 0.15), light: Color(white: 0.3), dark: Color(white: 0.05)).opacity(0.9))
                        .padding(.bottom, 8)
                        .transition(.opacity)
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
            .padding(.horizontal, 24)
            .padding(.vertical, 14)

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
                    }
                }
                .transition(.opacity)
            }
        }
        .animation(.easeOut(duration: 0.18), value: state.offer)
        .animation(.easeOut(duration: 0.15), value: state.panel)
        .animation(.easeOut(duration: 0.18), value: state.station)
        .animation(.easeOut(duration: 0.2), value: state.toast)
        .animation(.easeOut(duration: 0.25), value: state.isDown)
    }
}

struct HeartsView: View {
    let hearts: Int
    let maxHearts: Int

    var body: some View {
        HStack(spacing: 4) {
            ForEach(0..<maxHearts, id: \.self) { index in
                PixelImage(name: index < hearts ? "ui_heart" : "ui_heart_empty", height: 22)
            }
        }
        .allowsHitTesting(false)
    }
}

struct CoinChip: View {
    let amount: Int

    var body: some View {
        HStack(spacing: 8) {
            PixelImage(name: "item_coin", height: 20)
            PixelText("\(amount)", size: 16)
        }
        .padding(.horizontal, 12)
        .frame(height: 46)
        .background(Bevel(fill: PixelStyle.button, light: PixelStyle.buttonLight, dark: PixelStyle.buttonDark))
        .allowsHitTesting(false)
    }
}

struct UnlockCard: View {
    let offer: UnlockOffer
    @ObservedObject var state: GameState

    var body: some View {
        let affordable = state.canAfford(offer.price)
        HStack(spacing: 14) {
            PixelImage(name: "ui_lock", height: 30)
            VStack(alignment: .leading, spacing: 6) {
                // What lies beyond stays a surprise until it is bought.
                PixelText("\(World.code(of: offer.tile)) Unknown land", size: 15, color: PixelStyle.ink, shadow: false)
                HStack(spacing: 6) {
                    PixelImage(name: ItemKind.coin.textureName, height: 14)
                    PixelText("\(offer.price)", size: 13, color: affordable ? PixelStyle.ink : PixelStyle.warn, shadow: false)
                }
            }
            PixelButton(title: "Unlock", kind: .accent, enabled: affordable, height: 38) {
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

/// The shared square panel with a title and a close button that every menu uses.
struct PanelFrame<Content: View>: View {
    let title: String
    @ObservedObject var state: GameState
    let content: Content

    init(title: String, state: GameState, @ViewBuilder content: () -> Content) {
        self.title = title
        self.state = state
        self.content = content()
    }

    var body: some View {
        ZStack {
            Color.black.opacity(0.45)
                .ignoresSafeArea()
                .onTapGesture { state.closePanel() }
            VStack(spacing: 12) {
                HStack(spacing: 12) {
                    PixelText(title, size: 20, color: PixelStyle.ink, shadow: false)
                    Spacer()
                    CoinChip(amount: state.count(.coin)).scaleEffect(0.8)
                    PixelButton(title: "X", width: 38, height: 34, action: state.closePanel)
                }
                content
            }
            .padding(16)
            .background(Bevel.panel)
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
                    PixelText("\(price.amount)", size: 12, color: state.count(price.item) >= price.amount ? PixelStyle.ink : PixelStyle.warn, shadow: false)
                }
            }
        }
    }
}

struct InventoryPanel: View {
    @ObservedObject var state: GameState
    private let slots = 15
    private let columns = Array(repeating: GridItem(.fixed(52), spacing: 6), count: 8)

    var body: some View {
        let owned = ItemKind.allCases.filter { state.count($0) > 0 }
        PanelFrame(title: "Items", state: state) {
            HStack(alignment: .top, spacing: 16) {
                VStack(spacing: 8) {
                    LazyVGrid(columns: columns, spacing: 6) {
                        ForEach(0..<max(slots, owned.count), id: \.self) { index in
                            if index < owned.count {
                                ItemSlot(item: owned[index], amount: state.count(owned[index])) {
                                    state.use(owned[index])
                                }
                            } else {
                                Bevel.slot.frame(width: 52, height: 52)
                            }
                        }
                    }
                    .frame(width: 8 * 52 + 7 * 6)
                    PixelText("Tap a berry or a potion to heal", size: 11, color: PixelStyle.ink, shadow: false)
                }
                VStack(spacing: 8) {
                    PixelText("Options", size: 14, color: PixelStyle.ink, shadow: false)
                    PixelButton(title: state.effectsMuted ? "Sounds: Off" : "Sounds: On", width: 150, height: 34, size: 13, action: state.toggleEffects)
                    PixelButton(title: state.musicMuted ? "Music: Off" : "Music: On", width: 150, height: 34, size: 13, action: state.toggleMusic)
                    Spacer().frame(height: 8)
                    PixelButton(title: "Save & quit", kind: .danger, width: 150, height: 34, size: 13) {
                        state.panel = nil
                        state.onQuit?()
                    }
                }
            }
        }
    }
}

/// The merchant sells potions and buys bundles of materials: the only way to earn coins.
struct ShopPanel: View {
    @ObservedObject var state: GameState
    private let columns = Array(repeating: GridItem(.fixed(122), spacing: 6), count: 4)

    var body: some View {
        PanelFrame(title: "Shop", state: state) {
            HStack(spacing: 10) {
                PixelImage(name: ItemKind.potion.textureName, height: 28)
                VStack(alignment: .leading, spacing: 4) {
                    PixelText("Potion", size: 14)
                    PixelText("Heals \(GameState.potionHealing) hearts", size: 10, color: Color(white: 0.9))
                }
                Spacer()
                CostChips(cost: [ItemAmount(item: .coin, amount: GameState.potionPrice)], state: state)
                PixelButton(title: "Buy", kind: .accent, enabled: state.canAfford(GameState.potionPrice), width: 70, height: 30, size: 13, action: state.buyPotion)
            }
            .padding(10)
            .frame(width: 4 * 122 + 3 * 6)
            .background(Bevel.slot)
            ScrollView {
                LazyVGrid(columns: columns, spacing: 6) {
                    ForEach(SellOffer.all, id: \.self) { offer in
                        VStack(spacing: 6) {
                            HStack(spacing: 4) {
                                PixelImage(name: offer.item.textureName, height: 16)
                                PixelText("\(offer.amount)", size: 12)
                                PixelText(">", size: 12)
                                PixelImage(name: ItemKind.coin.textureName, height: 14)
                                PixelText("\(offer.coins)", size: 12)
                            }
                            PixelButton(title: "Sell", enabled: state.count(offer.item) >= offer.amount, width: 80, height: 28, size: 12) {
                                state.sell(offer)
                            }
                        }
                        .frame(width: 122)
                        .padding(.vertical, 8)
                        .background(Bevel.slot)
                    }
                }
            }
            .frame(height: 200)
        }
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
                    HStack(spacing: 12) {
                        PixelImage(name: tool.textureName(level: level), height: 30)
                        VStack(alignment: .leading, spacing: 4) {
                            PixelText(tool.title, size: 14)
                            PixelText("Level \(level)", size: 10, color: Color(white: 0.9))
                        }
                        .frame(width: 80, alignment: .leading)
                        if maxed {
                            Spacer()
                            PixelText("Max level", size: 13)
                        } else {
                            CostChips(cost: cost, state: state)
                            Spacer()
                            PixelButton(title: "Upgrade", kind: .accent, enabled: state.has(cost), height: 30, size: 12) {
                                state.upgrade(tool)
                            }
                        }
                    }
                    .padding(10)
                    .frame(width: 500)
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
            ForEach(0..<World.tileCount, id: \.self) { tile in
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
    private let width: CGFloat = 124

    var body: some View {
        let scale = width / MapGeometry.size.width
        VStack(alignment: .leading, spacing: 4) {
            Button {
                state.open(.map)
            } label: {
                MapCanvas(state: state, scale: scale, showsNames: false)
                    .padding(3)
                    .background(Color.black)
            }
            .buttonStyle(.plain)
            if let tile = state.currentTile {
                PixelText(World.label(of: tile), size: 11)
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
