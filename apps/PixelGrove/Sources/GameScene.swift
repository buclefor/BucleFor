import SpriteKit
import UIKit

final class GameScene: SKScene {
    private var map = GameMap(width: 48, height: 36, seed: 7)
    private let world = SKNode()
    private let cameraNode = SKCameraNode()
    private let hud = SKNode()

    private let hero = SKNode()
    private let heroBody = SKSpriteNode(texture: Sprites.hero(.down, step: 0))
    private let heldTool = SKSpriteNode(texture: Sprites.sword)
    private var facing = Facing.down
    private var health = 5
    private let maxHealth = 5
    private var tools: Set<Tool> = []
    private var inventory: [Resource: Int] = [.wood: 0, .stone: 0, .gel: 0, .gem: 0]
    private var isSwinging = false
    private var actionCooldown: CGFloat = 0
    private var invulnerableTime: CGFloat = 0
    private var walkTime: CGFloat = 0

    private var slimes: [Slime] = []
    private var harvestables: [Harvestable] = []
    private var pickups: [Pickup] = []
    private var pads: [CraftingPad] = []
    private var payTimer: CGFloat = 0

    private var moveInput = CGVector.zero
    private var joystickTouch: UITouch?
    private var joystickOrigin = CGPoint.zero
    private let joystickBase = SKShapeNode(circleOfRadius: 50)
    private let joystickKnob = SKShapeNode(circleOfRadius: 22)
    private var heartNodes: [SKSpriteNode] = []
    private var toolIcons: [Tool: SKSpriteNode] = [:]
    private var resourceIcons: [Resource: SKSpriteNode] = [:]
    private var resourceLabels: [Resource: SKLabelNode] = [:]
    private let hudOrder: [Resource] = [.wood, .stone, .gel, .gem]
    private let vignette = SKSpriteNode(texture: PixelArt.radialTexture(
        size: 256, inner: .clear, outer: UIColor.black.withAlphaComponent(0.55), innerStop: 0.6))
    private let sunlight = SKSpriteNode(texture: ProceduralArt.sunlight)
    private let screenFlash = SKSpriteNode(color: .white, size: CGSize(width: 10, height: 10))

    private var shakeTime: CGFloat = 0
    private var spawnTimer: CGFloat = 0
    private var lastUpdate: TimeInterval = 0
    private var isSetUp = false
    private let haptics = UIImpactFeedbackGenerator(style: .medium)

    // MARK: - Setup

    override func didMove(to view: SKView) {
        guard !isSetUp else { return }
        isSetUp = true
        backgroundColor = PixelArt.color(0x0F3D2E)
        addChild(world)
        addChild(cameraNode)
        camera = cameraNode
        hud.zPosition = 1000
        cameraNode.addChild(hud)

        buildWorld()
        buildHero()
        buildPads()
        buildAmbience()
        buildHUD()
        for _ in 0..<10 { spawnSlime(animated: false) }
        layoutHUD()
        cameraNode.position = hero.position
        showTitle()
    }

    override func didChangeSize(_ oldSize: CGSize) {
        guard isSetUp else { return }
        layoutHUD()
    }

    private func buildWorld() {
        let ground = SKSpriteNode(texture: map.groundTexture())
        ground.anchorPoint = .zero
        world.addChild(ground)

        let frameCount = 6
        let waterFrames = (0..<frameCount).map { map.waterTexture(frame: $0, frameCount: frameCount) }
        let water = SKSpriteNode(texture: waterFrames[0])
        water.anchorPoint = .zero
        water.zPosition = 1
        water.run(.repeatForever(.animate(with: waterFrames, timePerFrame: 0.22)))
        world.addChild(water)

        var rng = SeededGenerator(state: 3)
        for y in 0..<map.height {
            for x in 0..<map.width {
                let tile = map.tile(x: x, y: y)
                let center = map.center(x: x, y: y)
                if tile == .tree || tile == .rock {
                    let isTree = tile == .tree
                    let textures = isTree ? Sprites.trees : Sprites.rocks
                    let item = Harvestable(
                        kind: isTree ? .tree : .rock, tileX: x, tileY: y, center: center,
                        texture: textures[Int.random(in: 0..<textures.count, using: &rng)],
                        isDecoration: map.isBorder(x: x, y: y))
                    item.node.zPosition = depth(item.node.position.y)
                    item.shadow.zPosition = 3
                    item.stump.zPosition = 4
                    world.addChild(item.shadow)
                    world.addChild(item.stump)
                    world.addChild(item.node)
                    if !item.isDecoration { harvestables.append(item) }
                } else if tile == .grass && Double.random(in: 0..<1, using: &rng) < 0.14 {
                    addSwayingPlant(near: center, using: &rng)
                }
            }
        }
    }

    private func addSwayingPlant(near center: CGPoint, using rng: inout SeededGenerator) {
        let plant = SKSpriteNode(texture: Sprites.flowers[Int.random(in: 0..<Sprites.flowers.count, using: &rng)])
        plant.anchorPoint = CGPoint(x: 0.5, y: 0)
        plant.position = CGPoint(
            x: center.x + CGFloat.random(in: -5...5, using: &rng),
            y: center.y + CGFloat.random(in: -6...4, using: &rng))
        plant.zPosition = 2
        plant.zRotation = -0.12
        let sway = SKAction.sequence([.rotate(toAngle: 0.12, duration: 1.1), .rotate(toAngle: -0.12, duration: 1.1)])
        sway.timingMode = .easeInEaseOut
        plant.run(.sequence([.wait(forDuration: Double.random(in: 0...1.5, using: &rng)), .repeatForever(sway)]))
        world.addChild(plant)
    }

    private func buildHero() {
        hero.position = map.spawnPoint
        let shadow = SKSpriteNode(texture: Sprites.shadow)
        shadow.alpha = 0.3
        hero.addChild(shadow)
        heroBody.anchorPoint = CGPoint(x: 0.5, y: 0.08)
        hero.addChild(heroBody)
        heldTool.position = CGPoint(x: 0, y: 6)
        heldTool.isHidden = true
        hero.addChild(heldTool)
        world.addChild(hero)
    }

    private func buildPads() {
        let spawn = map.spawnPoint
        let tile = CGFloat(GameMap.tileSize)
        for (index, tool) in Tool.allCases.enumerated() {
            let offset = index == 0 ? -2.2 * tile : 2.2 * tile
            let pad = CraftingPad(tool: tool, position: CGPoint(x: spawn.x + offset, y: spawn.y + 1.5 * tile))
            pad.node.zPosition = 5
            world.addChild(pad.node)
            pads.append(pad)
        }
    }

    private func buildAmbience() {
        let mapCenter = CGPoint(x: map.pixelWidth / 2, y: map.pixelHeight / 2)
        let mapRange = CGVector(dx: map.pixelWidth, dy: map.pixelHeight)

        let fireflies = SKEmitterNode()
        fireflies.particleTexture = Sprites.firefly
        fireflies.particleBirthRate = 22
        fireflies.particleLifetime = 6
        fireflies.particleLifetimeRange = 2
        fireflies.particlePositionRange = mapRange
        fireflies.particleSpeed = 5
        fireflies.particleSpeedRange = 6
        fireflies.emissionAngleRange = .pi * 2
        fireflies.particleAlphaSequence = SKKeyframeSequence(keyframeValues: [0, 1, 0.3, 1, 0] as [NSNumber], times: [0, 0.25, 0.5, 0.75, 1])
        fireflies.particleBlendMode = .add
        fireflies.position = mapCenter
        fireflies.zPosition = 50
        fireflies.advanceSimulationTime(6)
        world.addChild(fireflies)

        let leaves = SKEmitterNode()
        leaves.particleTexture = Sprites.leaf
        leaves.particleBirthRate = 4
        leaves.particleLifetime = 8
        leaves.particlePositionRange = mapRange
        leaves.particleSpeed = 12
        leaves.particleSpeedRange = 5
        leaves.emissionAngle = -.pi / 2 - 0.4
        leaves.xAcceleration = 3
        leaves.particleRotationRange = .pi
        leaves.particleRotationSpeed = 2.5
        leaves.particleAlphaSequence = SKKeyframeSequence(keyframeValues: [0, 1, 1, 0] as [NSNumber], times: [0, 0.15, 0.8, 1])
        leaves.position = mapCenter
        leaves.zPosition = 49
        leaves.advanceSimulationTime(8)
        world.addChild(leaves)

        // Soft cloud shadows drifting over the whole forest.
        let cloudTexture = PixelArt.radialTexture(size: 64, inner: UIColor.black.withAlphaComponent(0.14), outer: .clear, innerStop: 0.35)
        for index in 0..<5 {
            let cloud = SKSpriteNode(texture: cloudTexture, size: CGSize(width: 220, height: 130))
            cloud.zPosition = 45
            let startX = CGFloat(index * 170).truncatingRemainder(dividingBy: map.pixelWidth)
            cloud.position = CGPoint(x: startX, y: CGFloat(index) / 5 * map.pixelHeight + 40)
            let speed: CGFloat = 9
            let firstLeg = SKAction.moveTo(x: map.pixelWidth + 150, duration: Double((map.pixelWidth + 150 - startX) / speed))
            let loop = SKAction.sequence([
                .moveTo(x: -150, duration: 0),
                .moveTo(x: map.pixelWidth + 150, duration: Double((map.pixelWidth + 300) / speed))
            ])
            cloud.run(.sequence([firstLeg, .repeatForever(loop)]))
            world.addChild(cloud)
        }
    }

    private func buildHUD() {
        sunlight.blendMode = .add
        sunlight.anchorPoint = CGPoint(x: 0.5, y: 1)
        hud.addChild(sunlight)
        vignette.zPosition = 1
        hud.addChild(vignette)
        screenFlash.alpha = 0
        screenFlash.zPosition = 2
        hud.addChild(screenFlash)

        for _ in 0..<maxHealth {
            let heart = SKSpriteNode(texture: Sprites.heart)
            heart.setScale(4)
            heart.zPosition = 10
            hud.addChild(heart)
            heartNodes.append(heart)
        }
        for tool in Tool.allCases {
            let icon = SKSpriteNode(texture: tool.texture)
            icon.setScale(3)
            icon.zRotation = -.pi / 4
            icon.zPosition = 10
            icon.isHidden = true
            hud.addChild(icon)
            toolIcons[tool] = icon
        }
        for resource in hudOrder {
            let icon = SKSpriteNode(texture: resource.texture)
            icon.setScale(3.5)
            icon.zPosition = 10
            hud.addChild(icon)
            resourceIcons[resource] = icon
            let label = SKLabelNode(fontNamed: "Menlo-Bold")
            label.fontSize = 22
            label.horizontalAlignmentMode = .left
            label.verticalAlignmentMode = .center
            label.zPosition = 10
            label.text = "0"
            hud.addChild(label)
            resourceLabels[resource] = label
        }

        joystickBase.strokeColor = UIColor.white.withAlphaComponent(0.5)
        joystickBase.fillColor = UIColor.white.withAlphaComponent(0.08)
        joystickBase.lineWidth = 3
        joystickBase.zPosition = 10
        joystickBase.alpha = 0
        hud.addChild(joystickBase)
        joystickKnob.strokeColor = .clear
        joystickKnob.fillColor = UIColor.white.withAlphaComponent(0.45)
        joystickKnob.zPosition = 11
        joystickKnob.alpha = 0
        hud.addChild(joystickKnob)
    }

    private func layoutHUD() {
        let width = size.width, height = size.height
        // Keep roughly eleven tiles across the shorter side of the screen.
        cameraNode.setScale(CGFloat(11 * GameMap.tileSize) / min(width, height))

        let top = height / 2 - 34
        sunlight.size = CGSize(width: width, height: height * 0.7)
        sunlight.position = CGPoint(x: 0, y: height / 2)
        vignette.size = CGSize(width: width * 1.2, height: height * 1.2)
        screenFlash.size = size
        let left = -width / 2 + 60
        for (index, heart) in heartNodes.enumerated() {
            heart.position = CGPoint(x: left + CGFloat(index) * 34, y: top)
        }
        for (index, tool) in Tool.allCases.enumerated() {
            toolIcons[tool]?.position = CGPoint(x: left + 4 + CGFloat(index) * 40, y: top - 46)
        }
        for (index, resource) in hudOrder.reversed().enumerated() {
            let x = width / 2 - 100 - CGFloat(index) * 82
            resourceIcons[resource]?.position = CGPoint(x: x, y: top)
            resourceLabels[resource]?.position = CGPoint(x: x + 16, y: top)
        }
    }

    private func showTitle() {
        let title = SKNode()
        title.position = CGPoint(x: 0, y: size.height * 0.2)
        title.zPosition = 20
        title.alpha = 0
        for (offset, color) in [(CGPoint(x: 3, y: -3), PixelArt.color(0x1A1C2C)), (CGPoint.zero, PixelArt.color(0xFFCD75))] {
            let label = SKLabelNode(fontNamed: "Menlo-Bold")
            label.text = "PIXEL GROVE"
            label.fontSize = 40
            label.fontColor = color
            label.position = offset
            title.addChild(label)
        }
        let hint = SKLabelNode(fontNamed: "Menlo-Bold")
        hint.text = "drag anywhere to move · walk up to things to act"
        hint.fontSize = 13
        hint.fontColor = UIColor.white.withAlphaComponent(0.85)
        hint.position = CGPoint(x: 0, y: -30)
        title.addChild(hint)
        hud.addChild(title)
        title.run(.sequence([
            .wait(forDuration: 0.3),
            .group([.fadeIn(withDuration: 0.8), .moveBy(x: 0, y: 10, duration: 0.8)]),
            .wait(forDuration: 3),
            .fadeOut(withDuration: 0.8),
            .removeFromParent()
        ]))
    }

    private func showToast(_ text: String) {
        let label = SKLabelNode(fontNamed: "Menlo-Bold")
        label.text = text
        label.fontSize = 28
        label.fontColor = PixelArt.color(0xFFCD75)
        label.position = CGPoint(x: 0, y: size.height * 0.15)
        label.zPosition = 20
        label.setScale(0.3)
        hud.addChild(label)
        let pop = SKAction.scale(to: 1, duration: 0.25)
        pop.timingMode = .easeOut
        label.run(.sequence([pop, .wait(forDuration: 1.4), .fadeOut(withDuration: 0.5), .removeFromParent()]))
    }

    // MARK: - Game loop

    override func update(_ currentTime: TimeInterval) {
        let dt = lastUpdate == 0 ? 0 : CGFloat(min(currentTime - lastUpdate, 1.0 / 30))
        lastUpdate = currentTime
        updateHero(dt)
        updateSlimes(dt)
        autoAct(dt)
        collectPickups(dt)
        feedPads(dt)
        updateCamera(dt)

        spawnTimer += dt
        if spawnTimer > 3 {
            spawnTimer = 0
            if slimes.count < 10 { spawnSlime(animated: true) }
        }
    }

    private func depth(_ y: CGFloat) -> CGFloat { 10 + (map.pixelHeight - y) / 1000 }

    private func updateHero(_ dt: CGFloat) {
        invulnerableTime = max(0, invulnerableTime - dt)
        let speed: CGFloat = isSwinging ? 30 : 64
        move(hero, by: CGVector(dx: moveInput.dx * speed * dt, dy: moveInput.dy * speed * dt))

        let isMoving = hypot(moveInput.dx, moveInput.dy) > 0.1
        if isMoving && !isSwinging { facing = Self.facingToward(moveInput) }
        walkTime = isMoving ? walkTime + dt : 0
        let cycle = [1, 0, 2, 0][Int(walkTime * 9) % 4]
        heroBody.texture = Sprites.hero(facing, step: isMoving ? cycle : 0)
        heroBody.xScale = facing == .left ? -1 : 1
        heroBody.position.y = isMoving && cycle != 0 ? 1 : 0
        hero.zPosition = depth(hero.position.y)
    }

    private static func facingToward(_ vector: CGVector) -> Facing {
        if abs(vector.dx) > abs(vector.dy) { return vector.dx > 0 ? .right : .left }
        return vector.dy > 0 ? .up : .down
    }

    private func updateSlimes(_ dt: CGFloat) {
        for slime in slimes {
            slime.node.zPosition = depth(slime.node.position.y)
            slime.hopTimer -= dt
            if slime.hopTimer <= 0 && !slime.isHopping { hop(slime) }
            if invulnerableTime == 0 && distance(slime.node.position, hero.position) < 11 {
                hurtHero(from: slime.node.position)
            }
        }
    }

    private func updateCamera(_ dt: CGFloat) {
        let viewWidth = size.width * cameraNode.xScale
        let viewHeight = size.height * cameraNode.yScale
        var target = CGPoint(x: hero.position.x, y: hero.position.y + 8)
        target.x = clamp(target.x, viewWidth / 2, map.pixelWidth - viewWidth / 2, fallback: map.pixelWidth / 2)
        target.y = clamp(target.y, viewHeight / 2, map.pixelHeight - viewHeight / 2, fallback: map.pixelHeight / 2)
        let blend = min(1, dt * 7)
        var position = CGPoint(
            x: cameraNode.position.x + (target.x - cameraNode.position.x) * blend,
            y: cameraNode.position.y + (target.y - cameraNode.position.y) * blend)
        if shakeTime > 0 {
            shakeTime -= dt
            position.x += CGFloat.random(in: -2...2)
            position.y += CGFloat.random(in: -2...2)
        }
        cameraNode.position = position
    }

    private func clamp(_ value: CGFloat, _ low: CGFloat, _ high: CGFloat, fallback: CGFloat) -> CGFloat {
        low > high ? fallback : min(max(value, low), high)
    }

    private func distance(_ a: CGPoint, _ b: CGPoint) -> CGFloat { hypot(a.x - b.x, a.y - b.y) }

    private func direction(from a: CGPoint, to b: CGPoint) -> CGVector {
        let length = max(distance(a, b), 0.001)
        return CGVector(dx: (b.x - a.x) / length, dy: (b.y - a.y) / length)
    }

    /// Moves a character one axis at a time so it slides along walls.
    private func move(_ node: SKNode, by delta: CGVector) {
        var position = node.position
        let stepX = CGPoint(x: position.x + delta.dx, y: position.y)
        if !map.isBlocked(stepX, radius: 5) { position = stepX }
        let stepY = CGPoint(x: position.x, y: position.y + delta.dy)
        if !map.isBlocked(stepY, radius: 5) { position = stepY }
        node.position = position
    }

    private func knockBack(_ node: SKNode, direction: CGVector, distance: CGFloat) {
        let duration: CGFloat = 0.15
        var travelled: CGFloat = 0
        node.run(.customAction(withDuration: Double(duration)) { [weak self] node, elapsed in
            let target = distance * min(elapsed / duration, 1)
            let step = target - travelled
            travelled = target
            self?.move(node, by: CGVector(dx: direction.dx * step, dy: direction.dy * step))
        }, withKey: "knockback")
    }

    // MARK: - Automatic actions

    /// Fights the closest slime in reach, otherwise chops or mines the closest tree or rock.
    private func autoAct(_ dt: CGFloat) {
        actionCooldown = max(0, actionCooldown - dt)
        guard !isSwinging, actionCooldown == 0 else { return }

        let slime = slimes
            .filter { distance($0.node.position, hero.position) < 22 }
            .min { distance($0.node.position, hero.position) < distance($1.node.position, hero.position) }
        if let slime = slime {
            let tool = TargetKind.slime.bestTool(from: tools)
            swing(tool, toward: slime.node.position)
            let reach = strikePoint()
            for target in slimes where distance(target.node.position, reach) < 19 {
                damage(target, power: TargetKind.slime.power(of: tool))
            }
            return
        }

        let feet = CGPoint(x: hero.position.x, y: hero.position.y + 3)
        let resource = harvestables
            .filter { !$0.isDepleted && distance($0.center, feet) < 19 }
            .min { distance($0.center, feet) < distance($1.center, feet) }
        if let resource = resource {
            let tool = resource.kind.bestTool(from: tools)
            swing(tool, toward: resource.center)
            hit(resource, power: resource.kind.power(of: tool))
        }
    }

    private func strikePoint() -> CGPoint {
        let vector = facing.vector
        return CGPoint(x: hero.position.x + vector.dx * 13, y: hero.position.y + vector.dy * 13)
    }

    private func swing(_ tool: Tool?, toward target: CGPoint) {
        isSwinging = true
        actionCooldown = tool == nil ? 0.5 : 0.38
        facing = Self.facingToward(direction(from: hero.position, to: target))
        haptics.impactOccurred(intensity: 0.4)
        let angle = facing.angle

        heroBody.run(.sequence([.moveBy(x: facing.vector.dx * 2, y: facing.vector.dy * 2, duration: 0.06), .moveTo(x: 0, duration: 0.1)]))
        if let tool = tool {
            heldTool.texture = tool.texture
            heldTool.size = tool.texture.size()
            heldTool.anchorPoint = tool.grip
            heldTool.isHidden = false
            heldTool.zPosition = facing == .up ? -0.5 : 0.5
            heldTool.zRotation = angle - .pi / 2 + 1.2
            heldTool.run(.sequence([.rotate(byAngle: -2.4, duration: 0.14), .wait(forDuration: 0.05), .hide()])) { [weak self] in
                self?.isSwinging = false
            }
        } else {
            run(.wait(forDuration: 0.18)) { [weak self] in self?.isSwinging = false }
        }

        let reach = strikePoint()
        let slash = SKSpriteNode(texture: Sprites.slash)
        slash.position = CGPoint(x: reach.x, y: reach.y + 6)
        slash.zRotation = angle
        slash.zPosition = 30
        slash.setScale(tool == nil ? 0.4 : 0.6)
        slash.blendMode = .add
        world.addChild(slash)
        slash.run(.sequence([
            .group([.scale(by: 1.8, duration: 0.16), .fadeOut(withDuration: 0.2)]),
            .removeFromParent()
        ]))
    }

    // MARK: - Trees and rocks

    private func hit(_ item: Harvestable, power: Int) {
        item.health -= power
        let wobble = SKAction.sequence([
            .moveBy(x: 1.5, y: 0, duration: 0.04), .moveBy(x: -3, y: 0, duration: 0.08), .moveBy(x: 1.5, y: 0, duration: 0.04)
        ])
        item.node.run(wobble)
        let isTree = item.kind == .tree
        burst(at: CGPoint(x: item.center.x, y: item.center.y + (isTree ? 12 : 4)),
              colors: isTree ? [0x8EDB6A, 0x2A8A47] : [0xFFFFFF, 0x6E7A9A], count: 10, speed: 45)
        guard item.health <= 0 else { return }

        item.isDepleted = true
        map.setTile(.grass, x: item.tileX, y: item.tileY)
        item.node.run(.group([.fadeOut(withDuration: 0.2), .scaleY(to: 0.3, duration: 0.2)]))
        item.shadow.run(.fadeOut(withDuration: 0.2))
        if isTree {
            item.stump.alpha = 1
            item.stump.isHidden = false
        }
        burst(at: CGPoint(x: item.center.x, y: item.center.y + 8),
              colors: isTree ? [0xFFCD75, 0x2A8A47, 0x0F3D2E] : [0xD0DAE8, 0x4A5272], count: 26, speed: 70)
        for _ in 0..<2 { dropPickup(item.drop, at: item.center) }
        if Int.random(in: 0..<5) == 0 { dropPickup(.gem, at: item.center) }
        shake(0.12)
        scheduleRegrow(item, after: 25)
    }

    private func scheduleRegrow(_ item: Harvestable, after delay: TimeInterval) {
        run(.wait(forDuration: delay)) { [weak self, weak item] in
            guard let self = self, let item = item else { return }
            let isOccupied = self.distance(self.hero.position, item.center) < 18
                || self.slimes.contains { self.distance($0.node.position, item.center) < 16 }
            if isOccupied {
                self.scheduleRegrow(item, after: 3)
                return
            }
            item.isDepleted = false
            item.health = item.maxHealth
            self.map.setTile(item.tile, x: item.tileX, y: item.tileY)
            item.stump.isHidden = true
            item.node.removeAllActions()
            item.node.alpha = 1
            item.node.setScale(0.2)
            let grow = SKAction.scale(to: 1, duration: 0.45)
            grow.timingMode = .easeOut
            item.node.run(grow)
            item.shadow.run(.fadeIn(withDuration: 0.45))
            self.burst(at: item.center, colors: [0xFFFFFF, 0x8EDB6A], count: 12, speed: 30)
        }
    }

    // MARK: - Slimes

    private func spawnSlime(animated: Bool) {
        for _ in 0..<40 {
            let x = Int.random(in: 2..<map.width - 2), y = Int.random(in: 2..<map.height - 2)
            let point = map.center(x: x, y: y)
            guard map.tile(x: x, y: y) == .grass, !map.isBlocked(point, radius: 5),
                  distance(point, hero.position) > 110 else { continue }
            let slime = Slime(position: point)
            world.addChild(slime.node)
            slimes.append(slime)
            if animated {
                slime.node.setScale(0)
                slime.node.run(.scale(to: 1, duration: 0.3))
                burst(at: point, colors: [0xFFFFFF, 0xA14FD1], count: 14, speed: 30)
            }
            return
        }
    }

    private func hop(_ slime: Slime) {
        let origin = slime.node.position
        let isChasing = distance(origin, hero.position) < 90
        let heading: CGVector
        if isChasing {
            heading = direction(from: origin, to: hero.position)
        } else {
            let angle = CGFloat.random(in: 0...(.pi * 2))
            heading = CGVector(dx: cos(angle), dy: sin(angle))
        }
        let target = CGPoint(x: origin.x + heading.dx * 14, y: origin.y + heading.dy * 14)
        let middle = CGPoint(x: origin.x + heading.dx * 7, y: origin.y + heading.dy * 7)
        guard !map.isBlocked(target, radius: 5), !map.isBlocked(middle, radius: 5) else {
            slime.hopTimer = 0.3
            return
        }

        slime.isHopping = true
        let squash = SKAction.group([.scaleX(to: 1.3, duration: 0.12), .scaleY(to: 0.7, duration: 0.12)])
        let rise = SKAction.moveBy(x: 0, y: 9, duration: 0.18)
        rise.timingMode = .easeOut
        let fall = SKAction.moveBy(x: 0, y: -9, duration: 0.18)
        fall.timingMode = .easeIn
        let stretch = SKAction.group([.scaleX(to: 0.8, duration: 0.12), .scaleY(to: 1.25, duration: 0.12)])
        let land = SKAction.sequence([
            .group([.scaleX(to: 1.25, duration: 0.07), .scaleY(to: 0.8, duration: 0.07)]),
            .scale(to: 1, duration: 0.12)
        ])
        slime.body.run(.sequence([squash, .group([stretch, .sequence([rise, fall])]), land]))
        slime.node.run(.sequence([.wait(forDuration: 0.12), .move(to: target, duration: 0.36)])) { [weak slime] in
            slime?.isHopping = false
            slime?.hopTimer = isChasing ? CGFloat.random(in: 0.25...0.6) : CGFloat.random(in: 0.6...1.6)
        }
    }

    private func damage(_ slime: Slime, power: Int) {
        slime.resetPose()
        slime.health -= power
        slime.hopTimer = 0.8
        slime.body.run(.sequence([.setTexture(Sprites.slimeFlash), .wait(forDuration: 0.09), .setTexture(Sprites.slime)]))
        knockBack(slime.node, direction: direction(from: hero.position, to: slime.node.position), distance: 16)
        burst(at: CGPoint(x: slime.node.position.x, y: slime.node.position.y + 5), colors: [0xFFFFFF, 0xFFCD75], count: 8, speed: 50)

        guard slime.health <= 0 else { return }
        slimes.removeAll { $0 === slime }
        slime.node.run(.sequence([
            .wait(forDuration: 0.16),
            .group([.scaleX(to: 1.6, duration: 0.12), .scaleY(to: 0.2, duration: 0.12), .fadeOut(withDuration: 0.12)]),
            .removeFromParent()
        ]))
        run(.wait(forDuration: 0.16)) { [weak self, weak slime] in
            guard let self = self, let position = slime?.node.position else { return }
            self.burst(at: CGPoint(x: position.x, y: position.y + 4), colors: [0xA14FD1, 0xFFFFFF, 0x5E2A8A], count: 36, speed: 70)
            self.dropPickup(.gem, at: position)
            for _ in 0..<Int.random(in: 1...2) { self.dropPickup(.gel, at: position) }
        }
        shake(0.18)
    }

    // MARK: - Hero health

    private func hurtHero(from source: CGPoint) {
        health -= 1
        invulnerableTime = 1.3
        updateHearts()
        knockBack(hero, direction: direction(from: source, to: hero.position), distance: 18)
        heroBody.run(.repeat(.sequence([.fadeAlpha(to: 0.15, duration: 0.08), .fadeAlpha(to: 1, duration: 0.08)]), count: 8))
        flash(color: PixelArt.color(0xB13E53), alpha: 0.35)
        shake(0.3)
        UIImpactFeedbackGenerator(style: .heavy).impactOccurred()

        if health <= 0 {
            burst(at: hero.position, colors: [0xFFFFFF, 0xFFCD75, 0xB13E53], count: 40, speed: 80)
            hero.position = map.spawnPoint
            health = maxHealth
            updateHearts()
            flash(color: .white, alpha: 0.8)
        }
    }

    private func updateHearts() {
        for (index, heart) in heartNodes.enumerated() {
            heart.texture = index < health ? Sprites.heart : Sprites.emptyHeart
        }
        if health > 0, health - 1 < heartNodes.count {
            heartNodes[health - 1].run(.sequence([.scale(to: 5, duration: 0.08), .scale(to: 4, duration: 0.12)]))
        }
    }

    // MARK: - Pickups

    private func dropPickup(_ resource: Resource, at point: CGPoint) {
        let pickup = Pickup(resource: resource)
        pickup.node.position = point
        pickup.node.zPosition = depth(point.y)
        let shadow = SKSpriteNode(texture: Sprites.shadow)
        shadow.alpha = 0.25
        shadow.setScale(0.6)
        pickup.node.addChild(shadow)
        let sprite = SKSpriteNode(texture: resource.texture)
        sprite.anchorPoint = CGPoint(x: 0.5, y: 0)
        pickup.node.addChild(sprite)
        world.addChild(pickup.node)
        pickups.append(pickup)

        // Pop out in a little arc, then bob in place until collected.
        let angle = CGFloat.random(in: 0...(.pi * 2))
        let scatter = SKAction.moveBy(x: cos(angle) * 12, y: sin(angle) * 8, duration: 0.4)
        scatter.timingMode = .easeOut
        pickup.node.run(scatter)
        let popUp = SKAction.moveBy(x: 0, y: 14, duration: 0.2)
        popUp.timingMode = .easeOut
        let popDown = SKAction.moveBy(x: 0, y: -14, duration: 0.2)
        popDown.timingMode = .easeIn
        let bob = SKAction.sequence([.moveBy(x: 0, y: 2, duration: 0.5), .moveBy(x: 0, y: -2, duration: 0.5)])
        bob.timingMode = .easeInEaseOut
        sprite.run(.sequence([popUp, popDown, .repeatForever(bob)]))

        if resource == .gem {
            let glint = SKSpriteNode(texture: Sprites.spark)
            glint.position = CGPoint(x: 2, y: 6)
            glint.blendMode = .add
            glint.alpha = 0
            sprite.addChild(glint)
            glint.run(.repeatForever(.sequence([
                .wait(forDuration: 0.9),
                .group([.fadeIn(withDuration: 0.1), .scale(to: 1.5, duration: 0.1)]),
                .group([.fadeOut(withDuration: 0.25), .scale(to: 1, duration: 0.25)])
            ])))
        }
    }

    private func collectPickups(_ dt: CGFloat) {
        for pickup in pickups {
            pickup.age += dt
            let gap = distance(pickup.node.position, hero.position)
            guard pickup.age > 0.5, gap < 56 else { continue }
            // Nearby pickups are pulled toward the hero like a magnet.
            let pull = direction(from: pickup.node.position, to: hero.position)
            let speed = 170 - gap * 2
            pickup.node.position = CGPoint(x: pickup.node.position.x + pull.dx * speed * dt, y: pickup.node.position.y + pull.dy * speed * dt)
            guard gap < 9 else { continue }
            pickups.removeAll { $0 === pickup }
            addToInventory(pickup.resource, amount: 1)
            burst(at: CGPoint(x: pickup.node.position.x, y: pickup.node.position.y + 5), colors: pickup.resource.burstColors, count: 12, speed: 40)
            pickup.node.removeFromParent()
            haptics.impactOccurred(intensity: 0.25)
        }
    }

    private func addToInventory(_ resource: Resource, amount: Int) {
        inventory[resource, default: 0] += amount
        resourceLabels[resource]?.text = "\(inventory[resource, default: 0])"
        if amount > 0 {
            resourceIcons[resource]?.run(.sequence([.scale(to: 4.8, duration: 0.08), .scale(to: 3.5, duration: 0.15)]))
        }
    }

    // MARK: - Crafting

    /// Standing on a crafting table pours the needed resources into it, one by one.
    private func feedPads(_ dt: CGFloat) {
        payTimer += dt
        guard payTimer > 0.12 else { return }
        payTimer = 0
        for pad in pads where !pad.isDone && distance(pad.node.position, hero.position) < 14 {
            guard let entry = pad.tool.recipe.first(where: { entry in
                pad.remaining[entry.0, default: 0] > 0 && inventory[entry.0, default: 0] > 0
            }) else { continue }
            let resource = entry.0
            addToInventory(resource, amount: -1)
            pad.remaining[resource, default: 0] -= 1
            pad.labels[resource]?.text = "\(pad.remaining[resource, default: 0])"
            if pad.remaining[resource, default: 0] == 0 { pad.labels[resource]?.fontColor = PixelArt.color(0x8EDB6A) }

            let token = SKSpriteNode(texture: resource.texture)
            token.position = CGPoint(x: hero.position.x, y: hero.position.y + 10)
            token.zPosition = 60
            world.addChild(token)
            let fly = SKAction.move(to: CGPoint(x: pad.node.position.x, y: pad.node.position.y + 4), duration: 0.22)
            fly.timingMode = .easeIn
            token.run(.sequence([fly, .removeFromParent()]))
            haptics.impactOccurred(intensity: 0.2)

            if pad.isPaid { craft(pad) }
        }
    }

    private func craft(_ pad: CraftingPad) {
        pad.isDone = true
        tools.insert(pad.tool)
        toolIcons[pad.tool]?.isHidden = false
        toolIcons[pad.tool]?.run(.sequence([.scale(to: 5, duration: 0.12), .scale(to: 3, duration: 0.2)]))
        showToast(pad.tool.title)
        flash(color: PixelArt.color(0xFFE8A0), alpha: 0.6)
        shake(0.2)
        UIImpactFeedbackGenerator(style: .heavy).impactOccurred()
        burst(at: pad.node.position, colors: [0xFFFFFF, 0xFFCD75, 0x73EFF7], count: 50, speed: 90)

        pad.costRow.run(.fadeOut(withDuration: 0.2))
        pad.ghost.removeAllActions()
        pad.ghost.alpha = 1
        let rise = SKAction.group([.moveBy(x: 0, y: 14, duration: 0.35), .scale(to: 1.6, duration: 0.35), .rotate(byAngle: .pi * 2, duration: 0.35)])
        let toHero = SKAction.customAction(withDuration: 0.3) { [weak self] node, elapsed in
            guard let self = self, let parent = node.parent else { return }
            let target = parent.convert(self.hero.position, from: self.world)
            let t = elapsed / 0.3
            node.position = CGPoint(x: node.position.x + (target.x - node.position.x) * t, y: node.position.y + (target.y - node.position.y) * t)
        }
        pad.ghost.run(.sequence([rise, toHero, .removeFromParent()]))
        pad.node.run(.sequence([.wait(forDuration: 0.8), .fadeAlpha(to: 0.4, duration: 0.4)]))
    }

    // MARK: - Effects

    private func burst(at point: CGPoint, colors: [UInt32], count: Int, speed: CGFloat) {
        let emitter = SKEmitterNode()
        emitter.particleTexture = Sprites.spark
        emitter.numParticlesToEmit = count
        emitter.particleBirthRate = 2000
        emitter.particleLifetime = 0.55
        emitter.particleLifetimeRange = 0.3
        emitter.particleSpeed = speed
        emitter.particleSpeedRange = speed * 0.6
        emitter.emissionAngleRange = .pi * 2
        emitter.yAcceleration = -90
        emitter.particleScaleSpeed = -1.2
        emitter.particleColorBlendFactor = 1
        let times = colors.indices.map { NSNumber(value: Double($0) / Double(max(colors.count - 1, 1))) }
        emitter.particleColorSequence = SKKeyframeSequence(keyframeValues: colors.map { PixelArt.color($0) }, times: times)
        emitter.position = point
        emitter.zPosition = 40
        world.addChild(emitter)
        emitter.run(.sequence([.wait(forDuration: 1.2), .removeFromParent()]))
    }

    private func shake(_ duration: CGFloat) {
        shakeTime = max(shakeTime, duration)
    }

    private func flash(color: UIColor, alpha: CGFloat) {
        screenFlash.color = color
        screenFlash.removeAllActions()
        screenFlash.alpha = alpha
        screenFlash.run(.fadeOut(withDuration: 0.35))
    }

    // MARK: - Touch controls

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {
        // A floating joystick appears wherever the finger lands; there are no buttons.
        guard joystickTouch == nil, let touch = touches.first else { return }
        let point = touch.location(in: cameraNode)
        joystickTouch = touch
        joystickOrigin = point
        joystickBase.position = point
        joystickKnob.position = point
        joystickBase.removeAllActions()
        joystickKnob.removeAllActions()
        joystickBase.alpha = 0.6
        joystickKnob.alpha = 0.6
    }

    override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard let joystickTouch = joystickTouch, touches.contains(joystickTouch) else { return }
        let point = joystickTouch.location(in: cameraNode)
        var offset = CGVector(dx: point.x - joystickOrigin.x, dy: point.y - joystickOrigin.y)
        let length = hypot(offset.dx, offset.dy)
        let maxRadius: CGFloat = 50
        if length > maxRadius {
            offset = CGVector(dx: offset.dx / length * maxRadius, dy: offset.dy / length * maxRadius)
        }
        joystickKnob.position = CGPoint(x: joystickOrigin.x + offset.dx, y: joystickOrigin.y + offset.dy)
        moveInput = length < 8 ? .zero : CGVector(dx: offset.dx / maxRadius, dy: offset.dy / maxRadius)
    }

    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard let joystickTouch = joystickTouch, touches.contains(joystickTouch) else { return }
        self.joystickTouch = nil
        moveInput = .zero
        joystickBase.run(.fadeOut(withDuration: 0.15))
        joystickKnob.run(.fadeOut(withDuration: 0.15))
    }

    override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent?) {
        touchesEnded(touches, with: event)
    }
}
