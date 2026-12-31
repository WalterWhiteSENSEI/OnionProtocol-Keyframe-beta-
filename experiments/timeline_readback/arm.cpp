// Two-link IK in shoulder-parent coordinates. The original XY experiment and
// the spatial experiment both accept complete batches over stdio.
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>

namespace {
constexpr double pi = 3.14159265358979323846;

struct Point {
    double x, y;
};

struct Angles {
    double shoulder, elbow;
};

double length(Point point) {
    return std::hypot(point.x, point.y);
}

Point rotate(Point point, double angle) {
    return {point.x * std::cos(angle) - point.y * std::sin(angle),
            point.x * std::sin(angle) + point.y * std::cos(angle)};
}

bool solve(Point upper, Point lower, Point target, Angles& result) {
    const double a = length(upper);
    const double b = length(lower);
    const double radius = length(target);
    if (!(a > 0 && b > 0 && radius > 0)) return false;
    const double cosine = (radius * radius - a * a - b * b) / (2 * a * b);
    if (std::abs(cosine) > 1 + 1e-12) return false;

    // Keep the positive bend branch for this test. Preserve the neutral offsets.
    const double bend = std::acos(std::max(-1.0, std::min(1.0, cosine)));
    const double upperAxis = std::atan2(upper.y, upper.x);
    const double lowerAxis = std::atan2(lower.y, lower.x);
    const double shoulder = std::atan2(target.y, target.x)
        - std::atan2(b * std::sin(bend), a + b * std::cos(bend)) - upperAxis;
    const double elbow = bend + upperAxis - lowerAxis;
    const Point first = rotate(upper, shoulder);
    const Point second = rotate(lower, shoulder + elbow);
    const double error = std::hypot(first.x + second.x - target.x, first.y + second.y - target.y);
    result = {shoulder * 180 / pi, elbow * 180 / pi};
    return error < 1e-9 && std::abs(result.shoulder) <= 30 && std::abs(result.elbow) <= 30;
}
int planar() {
    Point upper, lower;
    if (!(std::cin >> upper.x >> upper.y >> lower.x >> lower.y)) return 1;
    std::cout << std::setprecision(16) << "READY" << std::endl;
    int count;
    while (std::cin >> count) {
        if (count < 2 || count > 4096) return 2;
        std::vector<Angles> keys(count);
        bool valid = true;
        for (auto& angles : keys) {
            Point target;
            if (!(std::cin >> target.x >> target.y)) return 3;
            if (!solve(upper, lower, target, angles)) valid = false;
        }
        if (!valid) {
            std::cout << "UNREACHABLE_OR_OUT_OF_RANGE" << std::endl;
            continue;
        }
        std::cout << count;
        for (auto key : keys) std::cout << ' ' << key.shoulder << ' ' << key.elbow;
        std::cout << std::endl;
    }
    return std::cin.eof() ? 0 : 4;
}

struct Vec3 {
    double x, y, z;
    Vec3 operator+(Vec3 v) const { return {x + v.x, y + v.y, z + v.z}; }
    Vec3 operator-(Vec3 v) const { return {x - v.x, y - v.y, z - v.z}; }
    Vec3 operator*(double factor) const { return {x * factor, y * factor, z * factor}; }
    double dot(Vec3 v) const { return x * v.x + y * v.y + z * v.z; }
    Vec3 cross(Vec3 v) const {
        return {y * v.z - z * v.y, z * v.x - x * v.z, x * v.y - y * v.x};
    }
    double norm() const { return std::sqrt(dot(*this)); }
};

std::istream& operator>>(std::istream& input, Vec3& v) {
    return input >> v.x >> v.y >> v.z;
}

struct Rotation {
    Vec3 xyz;
    double w;
    Vec3 apply(Vec3 v) const {
        const Vec3 t = xyz.cross(v) * 2;
        return v + t * w + xyz.cross(t);
    }
    Rotation inverse() const { return {xyz * -1, w}; }
};

std::ostream& operator<<(std::ostream& output, Rotation q) {
    return output << q.xyz.x << ' ' << q.xyz.y << ' ' << q.xyz.z << ' ' << q.w;
}

// Shortest swing, with no extra twist. Each joint is limited to 30 degrees
// from the neutral pose for this experiment, so antipodal vectors are rejected.
bool swing(Vec3 from, Vec3 to, Rotation& rotation) {
    const double scale = from.norm() * to.norm();
    if (!(scale > 0 && from.dot(to) >= scale * std::cos(pi / 6))) return false;
    const Vec3 cross = from.cross(to);
    const double scalar = scale + from.dot(to);
    const double norm = std::hypot(cross.norm(), scalar);
    rotation = {cross * (1 / norm), scalar / norm};
    return true;
}

struct Pose {
    Rotation shoulder, elbow;
};

bool solveSpatial(Vec3 upper, Vec3 lower, Vec3 pole, Vec3 target, Pose& pose) {
    const double a = upper.norm(), b = lower.norm(), radius = target.norm();
    if (!(radius > 1e-9 && radius <= a + b + 1e-12 && radius >= std::abs(a - b) - 1e-12))
        return false;
    const Vec3 axis = target * (1 / radius);
    const Vec3 bend = pole - axis * axis.dot(pole);
    if (!(bend.norm() > 1e-8 * pole.norm())) return false;

    // Intersect the two reach spheres, then pick the point facing the pole.
    const double along = (a * a - b * b + radius * radius) / (2 * radius);
    const double height = std::sqrt(std::max(0.0, a * a - along * along));
    const Vec3 elbow = axis * along + bend * (height / bend.norm());
    if (!swing(upper, elbow, pose.shoulder)) return false;
    const Vec3 localForearm = pose.shoulder.inverse().apply(target - elbow);
    if (!swing(lower, localForearm, pose.elbow)) return false;
    const Vec3 wrist = pose.shoulder.apply(upper + pose.elbow.apply(lower));
    return (target - wrist).norm() < 1e-9;
}

int spatial() {
    Vec3 upper, lower, pole;
    if (!(std::cin >> upper >> lower >> pole) ||
        !(upper.norm() > 1e-9 && lower.norm() > 1e-9 && pole.norm() > 1e-9)) return 1;
    std::cout << std::setprecision(17) << "READY" << std::endl;
    int count;
    while (std::cin >> count) {
        if (count < 2 || count > 4096) return 2;
        std::vector<Pose> poses(count);
        bool valid = true;
        for (auto& pose : poses) {
            Vec3 target;
            if (!(std::cin >> target)) return 3;
            if (!solveSpatial(upper, lower, pole, target, pose)) valid = false;
        }
        if (!valid) {
            std::cout << "UNREACHABLE_OR_OUT_OF_RANGE" << std::endl;
            continue;
        }
        std::cout << count;
        for (const auto& pose : poses) std::cout << ' ' << pose.shoulder << ' ' << pose.elbow;
        std::cout << std::endl;
    }
    return std::cin.eof() ? 0 : 4;
}
}  // namespace

int main(int argc, char** argv) {
    if (argc == 1) return planar();
    if (argc == 2 && std::string(argv[1]) == "--spatial") return spatial();
    return 1;
}
