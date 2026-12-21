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
                SpriteView(scene: scene, isPaused: state.showInventory).ignoresSafeArea()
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
                    HeartsView(hearts: state.hearts, maxHearts: state.maxHearts)
                    Spacer()
                    HStack(spacing: 10) {
                        CoinChip(amount: state.count(.coin))
                        Button {
                            SoundBank.shared.play(.open, pitchJitter: 0)
                            state.showInventory = true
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
                if let offer = state.offer, !state.showInventory {
                    UnlockCard(offer: offer, state: state)
                        .transition(.move(edge: .bottom).combined(with: .opacity))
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

            if state.showInventory {
                InventoryPanel(state: state)
                    .transition(.scale(scale: 0.85).combined(with: .opacity))
            }
        }
        .animation(.spring(response: 0.3, dampingFraction: 0.75), value: state.offer)
        .animation(.spring(response: 0.3, dampingFraction: 0.75), value: state.showInventory)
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
        let affordable = state.canAfford(offer.cost)
        HStack(spacing: 14) {
            PixelImage(name: "ui_lock", height: 30)
            VStack(alignment: .leading, spacing: 4) {
                Text(offer.name)
                    .font(.system(size: 17, weight: .heavy, design: .rounded))
                    .foregroundColor(Palette.ink)
                HStack(spacing: 10) {
                    ForEach(offer.cost, id: \.self) { price in
                        let have = state.count(price.item)
                        HStack(spacing: 3) {
                            PixelImage(name: price.item.textureName, height: 16)
                            Text("\(min(have, price.amount))/\(price.amount)")
                                .font(.system(size: 14, weight: .bold, design: .rounded))
                                .foregroundColor(have >= price.amount ? Palette.ink : Palette.pink)
                                .monospacedDigit()
                        }
                    }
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

struct InventoryPanel: View {
    @ObservedObject var state: GameState
    private let slots = 12
    private let columns = Array(repeating: GridItem(.fixed(58), spacing: 10), count: 6)

    var body: some View {
        let owned = ItemKind.allCases.filter { state.count($0) > 0 }
        ZStack {
            Color.black.opacity(0.35)
                .ignoresSafeArea()
                .onTapGesture { close() }
            VStack(spacing: 12) {
                HStack {
                    Text("Items")
                        .font(.system(size: 22, weight: .heavy, design: .rounded))
                        .foregroundColor(Palette.ink)
                    Spacer()
                    Button(action: close) {
                        Image(systemName: "xmark")
                            .font(.system(size: 15, weight: .heavy))
                            .foregroundColor(Palette.ink)
                            .frame(width: 34, height: 34)
                            .background(Circle().fill(Palette.soft))
                    }
                    .buttonStyle(.plain)
                }
                LazyVGrid(columns: columns, spacing: 10) {
                    ForEach(0..<slots, id: \.self) { index in
                        if index < owned.count {
                            ItemSlot(item: owned[index], amount: state.count(owned[index])) {
                                if owned[index] == .berry { state.eatBerry() }
                            }
                        } else {
                            RoundedRectangle(cornerRadius: 14)
                                .fill(Palette.soft.opacity(0.6))
                                .frame(width: 58, height: 58)
                        }
                    }
                }
                Text(state.count(.berry) > 0 ? "Tap a berry to heal one heart" : "Hit trees, rocks and slimes to find items")
                    .font(.system(size: 13, weight: .semibold, design: .rounded))
                    .foregroundColor(Palette.ink.opacity(0.6))
            }
            .padding(18)
            .background(RoundedRectangle(cornerRadius: 26).fill(Palette.cream))
            .overlay(RoundedRectangle(cornerRadius: 26).stroke(Palette.ink, lineWidth: 3))
        }
    }

    private func close() {
        SoundBank.shared.play(.close, pitchJitter: 0)
        state.showInventory = false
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
