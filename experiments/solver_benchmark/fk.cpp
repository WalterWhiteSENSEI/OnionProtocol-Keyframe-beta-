// Offline parity benchmark for GameRig.arrays. All matrices are row-major doubles.
#include <cmath>
#include <cstring>

namespace {
template <int N>
void multiply(const double* parent, const double* local, double* out) {
    for (int row = 0; row < N; ++row) {
        for (int col = 0; col < N; ++col) {
            double value = 0.0;
            for (int k = 0; k < N; ++k) {
                value += parent[row * N + k] * local[k * N + col];
            }
            out[row * N + col] = value;
        }
    }
}

// Absolute extrinsic ZXY in degrees, stored as XYZ in the capture.
void rotationZXY(const double* xyz, double* r) {
    constexpr double rad = 0.017453292519943295;
    const double cx = std::cos(xyz[0] * rad), sx = std::sin(xyz[0] * rad);
    const double cy = std::cos(xyz[1] * rad), sy = std::sin(xyz[1] * rad);
    const double cz = std::cos(xyz[2] * rad), sz = std::sin(xyz[2] * rad);
    r[0] = cy * cz + sy * sx * sz;
    r[1] = -cy * sz + sy * sx * cz;
    r[2] = sy * cx;
    r[3] = cx * sz;
    r[4] = cx * cz;
    r[5] = -sx;
    r[6] = -sy * cz + cy * sx * sz;
    r[7] = sy * sz + cy * sx * cz;
    r[8] = cy * cx;
}
}  // namespace

// The caller checks indices, dimensions and parent order before timing.
extern "C" __declspec(dllexport)
void forwardPose(int count, const int* order, const int* parent, const int* channel,
                 const double* local, const double* rotation, const double* scale,
                 const double* initial, const double* q, double* world, double* orientation) {
    for (int step = 0; step < count; ++step) {
        const int node = order[step];
        const int offset = channel[node];
        const double* matrix = local + node * 16;
        const double* axes = rotation + node * 9;
        double changedMatrix[16], changedAxes[9];
        if (offset >= 0 && (q[offset] != initial[offset] ||
                            q[offset+1] != initial[offset+1] ||
                            q[offset+2] != initial[offset+2])) {
            rotationZXY(q + offset, changedAxes);
            std::memcpy(changedMatrix, matrix, sizeof(changedMatrix));
            for (int row = 0; row < 3; ++row) {
                for (int col = 0; col < 3; ++col) {
                    changedMatrix[row*4 + col] = changedAxes[row*3 + col] * scale[node*3 + col];
                }
            }
            matrix = changedMatrix;
            axes = changedAxes;
        }

        const int p = parent[node];
        if (p < 0) {
            std::memcpy(world + node*16, matrix, 16 * sizeof(double));
            std::memcpy(orientation + node*9, axes, 9 * sizeof(double));
        } else {
            multiply<4>(world + p*16, matrix, world + node*16);
            multiply<3>(orientation + p*9, axes, orientation + node*9);
        }
    }
}
