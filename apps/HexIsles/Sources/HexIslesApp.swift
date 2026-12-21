import SpriteKit
import SwiftUI

@main
struct HexIslesApp: App {
    var body: some Scene {
        WindowGroup {
            GameView()
        }
    }
}

enum Palette {
    static let ink = Color(red: 0.2, green: 0.12, blue: 0.25)
    static let cream = Color(red: 1, green: 0.97, blue: 0.91)
    static let pink = Color(red: 1, green: 0.45, blue: 0.62)
    static let soft = Color(red: 0.93, green: 0.88, blue: 0.82)
}

struct GameView: View {
    @StateObject private var state = GameState()
    @State private var scene: GameScene?

    var body: some View {
        ZStack {
            Color(red: 0.36, green: 0.76, blue: 0.94).ignoresSafeArea()
            if let scene = scene {
                SpriteView(scene: scene, isPaused: state.panel != nil).ignoresSafeArea()
            }
            HUDView(state: state)
        }
        .statusBar(hidden: true)
        .onAppear {
            if scene == nil { scene = GameScene(size: CGSize(width: 844, height: 390), state: state) }
        }
    }
}

struct PixelImage: View {
    let name: String
    let height: CGFloat

    var body: some View {
        if let image = UIImage(named: name) {
            Image(uiImage: image)
                .interpolation(.none)
                .resizable()
                .aspectRatio(contentMode: .fit)
                .frame(height: height)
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
                                .background(RoundedRectangle(cornerRadius: 14).fill(Palette.cream))
                                .overlay(RoundedRectangle(cornerRadius: 14).stroke(Palette.ink, lineWidth: 3))
                        }
                        .buttonStyle(.plain)
                    }
                }
                Spacer()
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
                Text("Oops!")
                    .font(.system(size: 40, weight: .heavy, design: .rounded))
                    .foregroundColor(.white)
                    .shadow(color: Palette.ink.opacity(0.6), radius: 0, x: 0, y: 3)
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
                .transition(.scale(scale: 0.85).combined(with: .opacity))
            }
        }
        .animation(.spring(response: 0.3, dampingFraction: 0.75), value: state.offer)
        .animation(.spring(response: 0.3, dampingFraction: 0.75), value: state.panel)
        .animation(.spring(response: 0.3, dampingFraction: 0.75), value: state.station)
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
                    .scaleEffect(index == hearts - 1 ? 1.08 : 1)
            }
        }
        .animation(.spring(response: 0.25, dampingFraction: 0.5), value: hearts)
        .allowsHitTesting(false)
    }
}

struct CoinChip: View {
    let amount: Int

    var body: some View {
        HStack(spacing: 6) {
            PixelImage(name: "item_coin", height: 20)
            Text("\(amount)")
                .font(.system(size: 18, weight: .heavy, design: .rounded))
                .foregroundColor(Palette.ink)
                .monospacedDigit()
        }
        .padding(.horizontal, 12)
        .frame(height: 46)
        .background(Capsule().fill(Palette.cream))
        .overlay(Capsule().stroke(Palette.ink, lineWidth: 3))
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
            VStack(alignment: .leading, spacing: 4) {
                Text(World.label(of: offer.tile))
                    .font(.system(size: 17, weight: .heavy, design: .rounded))
                    .foregroundColor(Palette.ink)
                HStack(spacing: 4) {
                    PixelImage(name: ItemKind.coin.textureName, height: 16)
                    Text("\(offer.price)")
                        .font(.system(size: 15, weight: .heavy, design: .rounded))
                        .foregroundColor(affordable ? Palette.ink : Palette.pink)
                        .monospacedDigit()
                }
            }
            Button {
                state.requestUnlock()
            } label: {
                Text("Unlock")
                    .font(.system(size: 16, weight: .heavy, design: .rounded))
                    .foregroundColor(.white)
                    .padding(.horizontal, 18)
                    .frame(height: 40)
                    .background(Capsule().fill(affordable ? Palette.pink : Color.gray.opacity(0.6)))
                    .overlay(Capsule().stroke(Palette.ink, lineWidth: 3))
            }
            .buttonStyle(.plain)
        }
        .padding(.leading, 16)
        .padding(.trailing, 8)
        .padding(.vertical, 8)
        .background(RoundedRectangle(cornerRadius: 22).fill(Palette.cream))
        .overlay(RoundedRectangle(cornerRadius: 22).stroke(Palette.ink, lineWidth: 3))
    }
}

struct StationButton: View {
    let station: Station
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 10) {
                PixelImage(name: station == .shop ? "item_potion" : Tool.pickaxe.textureName(level: 1), height: 24)
                Text(station.title)
                    .font(.system(size: 17, weight: .heavy, design: .rounded))
                    .foregroundColor(.white)
            }
            .padding(.horizontal, 22)
            .frame(height: 46)
            .background(Capsule().fill(Palette.pink))
            .overlay(Capsule().stroke(Palette.ink, lineWidth: 3))
        }
        .buttonStyle(.plain)
    }
}

/// The shared cream card with a title and a close button that every menu uses.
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
            Color.black.opacity(0.35)
                .ignoresSafeArea()
                .onTapGesture { state.closePanel() }
            VStack(spacing: 12) {
                HStack {
                    Text(title)
                        .font(.system(size: 22, weight: .heavy, design: .rounded))
                        .foregroundColor(Palette.ink)
                    Spacer()
                    CoinChip(amount: state.count(.coin)).scaleEffect(0.8)
                    Button(action: state.closePanel) {
                        Image(systemName: "xmark")
                            .font(.system(size: 15, weight: .heavy))
                            .foregroundColor(Palette.ink)
                            .frame(width: 34, height: 34)
                            .background(Circle().fill(Palette.soft))
                    }
                    .buttonStyle(.plain)
                }
                content
            }
            .padding(18)
            .background(RoundedRectangle(cornerRadius: 26).fill(Palette.cream))
            .overlay(RoundedRectangle(cornerRadius: 26).stroke(Palette.ink, lineWidth: 3))
        }
    }
}

struct PillButton: View {
    let title: String
    let enabled: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.system(size: 14, weight: .heavy, design: .rounded))
                .foregroundColor(.white)
                .padding(.horizontal, 14)
                .frame(height: 32)
                .background(Capsule().fill(enabled ? Palette.pink : Color.gray.opacity(0.55)))
                .overlay(Capsule().stroke(Palette.ink, lineWidth: 2.5))
        }
        .buttonStyle(.plain)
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
                    Text("\(price.amount)")
                        .font(.system(size: 14, weight: .bold, design: .rounded))
                        .foregroundColor(state.count(price.item) >= price.amount ? Palette.ink : Palette.pink)
                        .monospacedDigit()
                }
            }
        }
    }
}

struct InventoryPanel: View {
    @ObservedObject var state: GameState
    private let slots = 12
    private let columns = Array(repeating: GridItem(.fixed(58), spacing: 10), count: 6)

    var body: some View {
        let owned = ItemKind.allCases.filter { state.count($0) > 0 }
        PanelFrame(title: "Items", state: state) {
            LazyVGrid(columns: columns, spacing: 10) {
                ForEach(0..<slots, id: \.self) { index in
                    if index < owned.count {
                        ItemSlot(item: owned[index], amount: state.count(owned[index])) {
                            state.use(owned[index])
                        }
                    } else {
                        RoundedRectangle(cornerRadius: 14)
                            .fill(Palette.soft.opacity(0.6))
                            .frame(width: 58, height: 58)
                    }
                }
            }
            Text("Tap a berry or a potion to heal")
                .font(.system(size: 13, weight: .semibold, design: .rounded))
                .foregroundColor(Palette.ink.opacity(0.6))
        }
    }
}

/// The merchant sells potions and buys bundles of materials for coins.
struct ShopPanel: View {
    @ObservedObject var state: GameState
    private let columns = Array(repeating: GridItem(.fixed(118), spacing: 8), count: 4)

    var body: some View {
        PanelFrame(title: "Shop", state: state) {
            HStack(spacing: 10) {
                PixelImage(name: ItemKind.potion.textureName, height: 30)
                VStack(alignment: .leading, spacing: 2) {
                    Text("Potion")
                        .font(.system(size: 16, weight: .heavy, design: .rounded))
                        .foregroundColor(Palette.ink)
                    Text("Heals \(GameState.potionHealing) hearts")
                        .font(.system(size: 12, weight: .semibold, design: .rounded))
                        .foregroundColor(Palette.ink.opacity(0.6))
                }
                Spacer()
                CostChips(cost: [ItemAmount(item: .coin, amount: GameState.potionPrice)], state: state)
                PillButton(title: "Buy", enabled: state.canAfford(GameState.potionPrice), action: state.buyPotion)
            }
            .padding(10)
            .background(RoundedRectangle(cornerRadius: 16).fill(Color.white))
            LazyVGrid(columns: columns, spacing: 8) {
                ForEach(SellOffer.all, id: \.self) { offer in
                    VStack(spacing: 6) {
                        HStack(spacing: 4) {
                            PixelImage(name: offer.item.textureName, height: 18)
                            Text("\(offer.amount)")
                                .font(.system(size: 13, weight: .heavy, design: .rounded))
                            Image(systemName: "arrow.right")
                                .font(.system(size: 10, weight: .heavy))
                            PixelImage(name: ItemKind.coin.textureName, height: 16)
                            Text("\(offer.coins)")
                                .font(.system(size: 13, weight: .heavy, design: .rounded))
                        }
                        .foregroundColor(Palette.ink)
                        PillButton(title: "Sell", enabled: state.count(offer.item) >= offer.amount) {
                            state.sell(offer)
                        }
                    }
                    .frame(width: 118)
                    .padding(.vertical, 8)
                    .background(RoundedRectangle(cornerRadius: 14).fill(Color.white))
                }
            }
        }
    }
}

/// The anvil raises a tool one level at a time; each level hits harder.
struct ForgePanel: View {
    @ObservedObject var state: GameState

    var body: some View {
        PanelFrame(title: "Forge", state: state) {
            VStack(spacing: 8) {
                ForEach(Tool.allCases) { tool in
                    let level = state.level(of: tool)
                    let maxed = level >= Tool.maxLevel
                    let cost = tool.upgradeCost(from: level)
                    HStack(spacing: 12) {
                        PixelImage(name: tool.textureName(level: level), height: 32)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(tool.title)
                                .font(.system(size: 16, weight: .heavy, design: .rounded))
                                .foregroundColor(Palette.ink)
                            Text("Level \(level)")
                                .font(.system(size: 12, weight: .semibold, design: .rounded))
                                .foregroundColor(Palette.ink.opacity(0.6))
                        }
                        .frame(width: 80, alignment: .leading)
                        if maxed {
                            Spacer()
                            Text("Max level")
                                .font(.system(size: 14, weight: .heavy, design: .rounded))
                                .foregroundColor(Palette.ink.opacity(0.6))
                        } else {
                            CostChips(cost: cost, state: state)
                            Spacer()
                            PillButton(title: "Upgrade", enabled: state.has(cost)) {
                                state.upgrade(tool)
                            }
                        }
                    }
                    .padding(10)
                    .frame(width: 440)
                    .background(RoundedRectangle(cornerRadius: 16).fill(Color.white))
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
                PixelImage(name: item.textureName, height: 34)
                    .frame(width: 58, height: 58)
                Text("\(amount)")
                    .font(.system(size: 13, weight: .heavy, design: .rounded))
                    .foregroundColor(Palette.ink)
                    .padding(.horizontal, 5)
                    .padding(.bottom, 3)
            }
            .background(RoundedRectangle(cornerRadius: 14).fill(Color.white))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(Palette.ink.opacity(0.85), lineWidth: 2.5))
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

/// The whole island drawn at a given scale: land, outlines of land still for sale, tile codes and the hero.
struct MapCanvas: View {
    @ObservedObject var state: GameState
    let scale: CGFloat
    let showsNames: Bool

    var body: some View {
        let size = CGSize(width: MapGeometry.size.width * scale, height: MapGeometry.size.height * scale)
        ZStack(alignment: .topLeading) {
            Color(red: 0.36, green: 0.76, blue: 0.94)
            if let image = state.mapImage {
                Image(uiImage: image)
                    .interpolation(.none)
                    .resizable()
                    .frame(width: size.width, height: size.height)
            }
            ForEach(0..<World.tileCount, id: \.self) { tile in
                if !state.unlockedTiles.contains(tile) {
                    MapGeometry.hexagon(tile: tile, scale: scale)
                        .stroke(Color.white.opacity(0.7), style: StrokeStyle(lineWidth: max(1, 2 * scale * 2), dash: [5, 4]))
                }
            }
            ForEach(0..<World.tileCount, id: \.self) { tile in
                let c = MapGeometry.pixel(World.center(of: tile))
                VStack(spacing: 1) {
                    Text(World.code(of: tile))
                        .font(.system(size: showsNames ? 16 : 9, weight: .heavy, design: .rounded))
                    if showsNames {
                        Text(World.tiles[tile].name)
                            .font(.system(size: 11, weight: .bold, design: .rounded))
                        if !state.unlockedTiles.contains(tile) {
                            HStack(spacing: 2) {
                                PixelImage(name: ItemKind.coin.textureName, height: 11)
                                Text("\(World.tiles[tile].price)")
                                    .font(.system(size: 11, weight: .heavy, design: .rounded))
                            }
                        }
                    }
                }
                .foregroundColor(.white)
                .shadow(color: Palette.ink.opacity(0.8), radius: 0, x: 0, y: 1.5)
                .fixedSize()
                .position(x: c.x * scale, y: c.y * scale)
            }
            let hero = MapGeometry.pixel(state.heroPosition)
            Circle()
                .fill(Color.white)
                .overlay(Circle().stroke(Palette.ink, lineWidth: 2))
                .frame(width: showsNames ? 12 : 7, height: showsNames ? 12 : 7)
                .position(x: hero.x * scale, y: hero.y * scale)
        }
        .frame(width: size.width, height: size.height)
    }
}

/// A small map of the whole island in the corner; tap it to open the big one.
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
                    .clipShape(RoundedRectangle(cornerRadius: 12))
                    .overlay(RoundedRectangle(cornerRadius: 12).stroke(Palette.ink, lineWidth: 3))
            }
            .buttonStyle(.plain)
            if let tile = state.currentTile {
                Text(World.label(of: tile))
                    .font(.system(size: 12, weight: .heavy, design: .rounded))
                    .foregroundColor(.white)
                    .shadow(color: Palette.ink.opacity(0.8), radius: 0, x: 0, y: 1.5)
                    .allowsHitTesting(false)
            }
        }
    }
}

/// The big map: pinch with two fingers to zoom, drag to look around.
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
                Color.black.opacity(0.55).ignoresSafeArea()
                MapCanvas(state: state, scale: fit, showsNames: true)
                    .clipShape(RoundedRectangle(cornerRadius: 18))
                    .overlay(RoundedRectangle(cornerRadius: 18).stroke(Palette.ink, lineWidth: 3))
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
                        withAnimation(.spring(response: 0.3, dampingFraction: 0.8)) {
                            zoom = 1
                            offset = .zero
                        }
                    }
                VStack {
                    HStack {
                        Spacer()
                        Button(action: state.closePanel) {
                            Image(systemName: "xmark")
                                .font(.system(size: 16, weight: .heavy))
                                .foregroundColor(Palette.ink)
                                .frame(width: 40, height: 40)
                                .background(Circle().fill(Palette.cream))
                                .overlay(Circle().stroke(Palette.ink, lineWidth: 3))
                        }
                        .buttonStyle(.plain)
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
