import SpriteKit
import UIKit

final class Slime {
    let node = SKNode()
    let body = SKSpriteNode(texture: Sprites.slime)
    var health = 2
    var hopTimer = CGFloat.random(in: 0.2...1.5)
    var isHopping = false

    init(position: CGPoint) {
        node.position = position
        let shadow = SKSpriteNode(texture: Sprites.shadow)
        shadow.alpha = 0.3
        shadow.yScale = 1.2
        node.addChild(shadow)
        body.anchorPoint = CGPoint(x: 0.5, y: 0.1)
        node.addChild(body)
    }

    func resetPose() {
        node.removeAllActions()
        body.removeAllActions()
        body.setScale(1)
        body.position = .zero
        body.texture = Sprites.slime
        isHopping = false
    }
}

final class GameScene: SKScene {
    private let map = GameMap(width: 48, height: 36, seed: 7)
    private let world = SKNode()
    private let cameraNode = SKCameraNode()
    private let hud = SKNode()

    private let hero = SKNode()
    private let heroBody = SKSpriteNode(texture: Sprites.hero(.down, step: 0))
    private let sword = SKSpriteNode(texture: Sprites.sword)
    private var facing = Facing.down
    private var health = 5
    private let maxHealth = 5
    private var gemCount = 0
    private var isAttacking = false
    private var invulnerableTime: CGFloat = 0
    private var walkTime: CGFloat = 0

    private var slimes: [Slime] = []
    private var gems: [SKNode] = []

    private var moveInput = CGVector.zero
    private var joystickTouch: UITouch?
    private var joystickOrigin = CGPoint.zero
    private let joystickBase = SKShapeNode(circleOfRadius: 50)
    private let joystickKnob = SKShapeNode(circleOfRadius: 22)
    private let attackButton = SKShapeNode(circleOfRadius: 40)
    private var heartNodes: [SKSpriteNode] = []
    private let gemIcon = SKSpriteNode(texture: Sprites.gem)
    private let gemLabel = SKLabelNode(fontNamed: "Menlo-Bold")
    private let vignette = SKSpriteNode(texture: PixelArt.radialTexture(
        size: 256, inner: .clear, outer: UIColor.black.withAlphaComponent(0.6), innerStop: 0.55))
    private let screenFlash = SKSpriteNode(color: .white, size: CGSize(width: 10, height: 10))

    private var shakeTime: CGFloat = 0
    private var spawnTimer: CGFloat = 0
    private var lastUpdate: TimeInterval = 0
    private var isSetUp = false
    private let haptics = UIImpactFeedbackGenerator(style: .medium)

    // MARK: - Setup

    override func didMove(to view: SKView) {
        view.isMultipleTouchEnabled = true
        guard !isSetUp else { return }
        isSetUp = true
        backgroundColor = PixelArt.color(0x15503A)
        addChild(world)
        addChild(cameraNode)
        camera = cameraNode
        hud.zPosition = 1000
        cameraNode.addChild(hud)

        buildWorld()
        buildHero()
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

        let waterFrames = (0..<4).map { map.waterTexture(frame: $0) }
        let water = SKSpriteNode(texture: waterFrames[0])
        water.anchorPoint = .zero
        water.zPosition = 1
        water.run(.repeatForever(.animate(with: waterFrames, timePerFrame: 0.35)))
        world.addChild(water)

        // Swaying flowers scattered on the grass.
        var rng = SeededGenerator(state: 3)
        for y in 0..<map.height {
            for x in 0..<map.width where map.tile(x: x, y: y) == .grass && Double.random(in: 0..<1, using: &rng) < 0.1 {
                let flower = SKSpriteNode(texture: Sprites.flowers[Int.random(in: 0..<3, using: &rng)])
                flower.anchorPoint = CGPoint(x: 0.5, y: 0)
                let center = map.center(x: x, y: y)
                flower.position = CGPoint(
                    x: center.x + CGFloat.random(in: -5...5, using: &rng),
                    y: center.y + CGFloat.random(in: -6...4, using: &rng))
                flower.zPosition = 2
                flower.zRotation = -0.15
                let sway = SKAction.sequence([
                    .rotate(toAngle: 0.15, duration: 1.1),
                    .rotate(toAngle: -0.15, duration: 1.1)
                ])
                sway.timingMode = .easeInEaseOut
                flower.run(.sequence([.wait(forDuration: Double.random(in: 0...1.5, using: &rng)), .repeatForever(sway)]))
                world.addChild(flower)
            }
        }
    }

    private func buildHero() {
        hero.position = map.spawnPoint
        let shadow = SKSpriteNode(texture: Sprites.shadow)
        shadow.alpha = 0.3
        hero.addChild(shadow)
        heroBody.anchorPoint = CGPoint(x: 0.5, y: 0.08)
        hero.addChild(heroBody)
        sword.anchorPoint = CGPoint(x: 0.5, y: 0)
        sword.position = CGPoint(x: 0, y: 6)
        sword.isHidden = true
        hero.addChild(sword)
        world.addChild(hero)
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
        let cloudTexture = PixelArt.radialTexture(size: 64, inner: UIColor.black.withAlphaComponent(0.16), outer: .clear, innerStop: 0.35)
        for index in 0..<5 {
            let cloud = SKSpriteNode(texture: cloudTexture, size: CGSize(width: 220, height: 130))
            cloud.zPosition = 45
            let y = CGFloat(index) / 5 * map.pixelHeight + 40
            let startX = CGFloat(index * 170).truncatingRemainder(dividingBy: map.pixelWidth)
            cloud.position = CGPoint(x: startX, y: y)
            let span = map.pixelWidth + 300
            let speed: CGFloat = 9
            let firstLeg = SKAction.moveTo(x: map.pixelWidth + 150, duration: Double((map.pixelWidth + 150 - startX) / speed))
            let loop = SKAction.sequence([.moveTo(x: -150, duration: 0), .moveTo(x: map.pixelWidth + 150, duration: Double(span / speed))])
            cloud.run(.sequence([firstLeg, .repeatForever(loop)]))
            world.addChild(cloud)
        }
    }

    private func buildHUD() {
        vignette.zPosition = 0
        hud.addChild(vignette)

        screenFlash.alpha = 0
        screenFlash.zPosition = 1
        hud.addChild(screenFlash)

        for _ in 0..<maxHealth {
            let heart = SKSpriteNode(texture: Sprites.heart)
            heart.setScale(4)
            heart.zPosition = 10
            hud.addChild(heart)
            heartNodes.append(heart)
        }

        gemIcon.setScale(4)
        gemIcon.zPosition = 10
        hud.addChild(gemIcon)
        gemLabel.fontSize = 28
        gemLabel.horizontalAlignmentMode = .left
        gemLabel.verticalAlignmentMode = .center
        gemLabel.zPosition = 10
        gemLabel.text = "0"
        hud.addChild(gemLabel)

        joystickBase.strokeColor = UIColor.white.withAlphaComponent(0.5)
        joystickBase.fillColor = UIColor.white.withAlphaComponent(0.08)
        joystickBase.lineWidth = 3
        joystickBase.zPosition = 10
        hud.addChild(joystickBase)
        joystickKnob.strokeColor = .clear
        joystickKnob.fillColor = UIColor.white.withAlphaComponent(0.45)
        joystickKnob.zPosition = 11
        hud.addChild(joystickKnob)

        attackButton.strokeColor = UIColor.white.withAlphaComponent(0.5)
        attackButton.fillColor = PixelArt.color(0xB13E53, alpha: 0.35)
        attackButton.lineWidth = 3
        attackButton.zPosition = 10
        let icon = SKSpriteNode(texture: Sprites.sword)
        icon.setScale(4)
        icon.zRotation = -.pi / 4
        attackButton.addChild(icon)
        hud.addChild(attackButton)
    }

    private func layoutHUD() {
        let width = size.width, height = size.height
        // Keep roughly eleven tiles across the shorter side of the screen.
        cameraNode.setScale(CGFloat(11 * GameMap.tileSize) / min(width, height))

        vignette.size = CGSize(width: width * 1.2, height: height * 1.2)
        screenFlash.size = size
        for (index, heart) in heartNodes.enumerated() {
            heart.position = CGPoint(x: -width / 2 + 40 + CGFloat(index) * 34, y: height / 2 - 70)
        }
        gemIcon.position = CGPoint(x: width / 2 - 90, y: height / 2 - 70)
        gemLabel.position = CGPoint(x: width / 2 - 68, y: height / 2 - 70)
        attackButton.position = CGPoint(x: width / 2 - 90, y: -height / 2 + 120)
        if joystickTouch == nil { resetJoystick() }
    }

    private func showTitle() {
        let title = SKNode()
        title.position = CGPoint(x: 0, y: size.height * 0.18)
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
        hint.text = "drag left to move · tap right to strike"
        hint.fontSize = 13
        hint.fontColor = UIColor.white.withAlphaComponent(0.85)
        hint.position = CGPoint(x: 0, y: -30)
        title.addChild(hint)
        hud.addChild(title)
        title.run(.sequence([
            .wait(forDuration: 0.3),
            .group([.fadeIn(withDuration: 0.8), .moveBy(x: 0, y: 10, duration: 0.8)]),
            .wait(forDuration: 2.5),
            .fadeOut(withDuration: 0.8),
            .removeFromParent()
        ]))
    }

    // MARK: - Game loop

    override func update(_ currentTime: TimeInterval) {
        let dt = lastUpdate == 0 ? 0 : CGFloat(min(currentTime - lastUpdate, 1.0 / 30))
        lastUpdate = currentTime
        updateHero(dt)
        updateSlimes(dt)
        collectGems()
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
        let speed: CGFloat = isAttacking ? 20 : 64
        move(hero, by: CGVector(dx: moveInput.dx * speed * dt, dy: moveInput.dy * speed * dt))

        let isMoving = hypot(moveInput.dx, moveInput.dy) > 0.1
        if isMoving && !isAttacking {
            if abs(moveInput.dx) > abs(moveInput.dy) {
                facing = moveInput.dx > 0 ? .right : .left
            } else {
                facing = moveInput.dy > 0 ? .up : .down
            }
        }
        walkTime = isMoving ? walkTime + dt : 0
        let cycle = [1, 0, 2, 0][Int(walkTime * 9) % 4]
        heroBody.texture = Sprites.hero(facing, step: isMoving ? cycle : 0)
        heroBody.xScale = facing == .left ? -1 : 1
        heroBody.position.y = isMoving && cycle != 0 ? 1 : 0
        hero.zPosition = depth(hero.position.y)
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

    // MARK: - Slimes

    private func spawnSlime(animated: Bool) {
        for _ in 0..<40 {
            let x = Int.random(in: 2..<map.width - 2), y = Int.random(in: 2..<map.height - 2)
            let point = map.center(x: x, y: y)
            guard map.tile(x: x, y: y) == .grass, distance(point, hero.position) > 110 else { continue }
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
        let toHero = distance(origin, hero.position)
        let isChasing = toHero < 90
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
            slime?.hopTimer = isChasing ? CGFloat.random(in: 0.2...0.5) : CGFloat.random(in: 0.6...1.6)
        }
    }

    private func damage(_ slime: Slime, from source: CGPoint) {
        slime.resetPose()
        slime.health -= 1
        slime.hopTimer = 0.7
        slime.body.run(.sequence([
            .setTexture(Sprites.slimeFlash),
            .wait(forDuration: 0.09),
            .setTexture(Sprites.slime)
        ]))
        knockBack(slime.node, direction: direction(from: source, to: slime.node.position), distance: 16)
        burst(at: CGPoint(x: slime.node.position.x, y: slime.node.position.y + 5), colors: [0xFFFFFF, 0xFFCD75], count: 8, speed: 50)

        guard slime.health <= 0 else { return }
        slimes.removeAll { $0 === slime }
        let position = slime.node.position
        slime.node.run(.sequence([
            .wait(forDuration: 0.1),
            .group([.scaleX(to: 1.6, duration: 0.12), .scaleY(to: 0.2, duration: 0.12), .fadeOut(withDuration: 0.12)]),
            .removeFromParent()
        ]))
        run(.wait(forDuration: 0.1)) { [weak self] in
            self?.burst(at: CGPoint(x: position.x, y: position.y + 4), colors: [0xA14FD1, 0xFFFFFF, 0x5E2A8A], count: 36, speed: 70)
            self?.dropGem(at: position)
        }
        shake(0.18)
    }

    // MARK: - Hero actions

    private func attack() {
        guard !isAttacking else { return }
        isAttacking = true
        haptics.impactOccurred(intensity: 0.5)
        let angle = facing.angle
        let vector = facing.vector

        sword.isHidden = false
        sword.zPosition = facing == .up ? -0.5 : 0.5
        sword.zRotation = angle - .pi / 2 + 1.2
        sword.run(.sequence([.rotate(byAngle: -2.4, duration: 0.14), .wait(forDuration: 0.05), .hide()])) { [weak self] in
            self?.isAttacking = false
        }

        let reach = CGPoint(x: hero.position.x + vector.dx * 13, y: hero.position.y + 6 + vector.dy * 13)
        let slash = SKSpriteNode(texture: Sprites.slash)
        slash.position = reach
        slash.zRotation = angle
        slash.zPosition = 30
        slash.setScale(0.6)
        slash.blendMode = .add
        world.addChild(slash)
        slash.run(.sequence([
            .group([.scale(to: 1.15, duration: 0.16), .fadeOut(withDuration: 0.2)]),
            .removeFromParent()
        ]))

        for slime in slimes where distance(slime.node.position, CGPoint(x: reach.x, y: reach.y - 6)) < 17 {
            damage(slime, from: hero.position)
        }
    }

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

    // MARK: - Gems

    private func dropGem(at point: CGPoint) {
        let gem = SKNode()
        gem.position = point
        gem.zPosition = depth(point.y)
        let shadow = SKSpriteNode(texture: Sprites.shadow)
        shadow.alpha = 0.25
        shadow.setScale(0.6)
        gem.addChild(shadow)
        let sprite = SKSpriteNode(texture: Sprites.gem)
        sprite.anchorPoint = CGPoint(x: 0.5, y: 0)
        gem.addChild(sprite)
        world.addChild(gem)
        gems.append(gem)

        let popUp = SKAction.moveBy(x: 0, y: 14, duration: 0.2)
        popUp.timingMode = .easeOut
        let popDown = SKAction.moveBy(x: 0, y: -14, duration: 0.2)
        popDown.timingMode = .easeIn
        let bob = SKAction.sequence([.moveBy(x: 0, y: 2, duration: 0.5), .moveBy(x: 0, y: -2, duration: 0.5)])
        bob.timingMode = .easeInEaseOut
        sprite.run(.sequence([popUp, popDown, .repeatForever(bob)]))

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

    private func collectGems() {
        for gem in gems where distance(gem.position, hero.position) < 12 {
            gems.removeAll { $0 === gem }
            gemCount += 1
            gemLabel.text = "\(gemCount)"
            gemIcon.run(.sequence([.scale(to: 5.5, duration: 0.08), .scale(to: 4, duration: 0.15)]))
            burst(at: CGPoint(x: gem.position.x, y: gem.position.y + 5), colors: [0x73EFF7, 0xFFFFFF], count: 16, speed: 45)
            gem.removeFromParent()
            haptics.impactOccurred(intensity: 0.3)
        }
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

    private func resetJoystick() {
        let restingPoint = CGPoint(x: -size.width / 2 + 100, y: -size.height / 2 + 120)
        joystickBase.position = restingPoint
        joystickKnob.position = restingPoint
        joystickBase.alpha = 0.5
        joystickKnob.alpha = 0.5
        moveInput = .zero
    }

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {
        for touch in touches {
            let point = touch.location(in: cameraNode)
            if point.x < 0 {
                guard joystickTouch == nil else { continue }
                joystickTouch = touch
                joystickOrigin = point
                joystickBase.position = point
                joystickKnob.position = point
                joystickBase.alpha = 1
                joystickKnob.alpha = 1
            } else {
                attackButton.run(.sequence([.scale(to: 0.85, duration: 0.05), .scale(to: 1, duration: 0.1)]))
                attack()
            }
        }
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
        resetJoystick()
    }

    override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent?) {
        touchesEnded(touches, with: event)
    }
}
