import ipaddress
import socket
import urllib.error
import urllib.parse
import urllib.request
import uuid

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import ProtectedError
from django.http import HttpResponse, JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Reward, Redemption, PointTransaction
from .permissions import is_petugas
from .serializers import (
    RewardSerializer,
    RedemptionSerializer,
    PointTransactionSerializer,
)
from .services import info_poin, hitung_poin


_IMAGE_PROXY_TIMEOUT = 10
_IMAGE_PROXY_MAX_BYTES = 8 * 1024 * 1024
_IMAGE_PROXY_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0 Safari/537.36"
)


def _is_safe_remote_image_url(url):
    """Hanya izinkan URL http(s) publik, bukan alamat internal/SSRF."""
    try:
        parsed = urllib.parse.urlparse(url)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError:
        return False

    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    if parsed.username or parsed.password:
        return False
    if port not in (80, 443):
        return False

    try:
        addresses = socket.getaddrinfo(
            parsed.hostname, port, type=socket.SOCK_STREAM
        )
    except (socket.gaierror, OSError, ValueError):
        return False

    if not addresses:
        return False

    for info in addresses:
        raw_address = info[4][0].split("%", 1)[0]
        try:
            address = ipaddress.ip_address(raw_address)
        except ValueError:
            return False
        if not address.is_global:
            return False

    return True


@require_GET
def proxy_reward_image(request):
    """Meneruskan gambar hadiah dari host eksternal lewat domain Django."""
    raw_url = request.GET.get("url", "").strip()
    if not raw_url:
        return JsonResponse(
            {"message": "Parameter url wajib diisi."}, status=400
        )
    if not _is_safe_remote_image_url(raw_url):
        return JsonResponse(
            {"message": "URL gambar tidak valid."}, status=400
        )

    upstream_request = urllib.request.Request(
        raw_url,
        headers={
            "User-Agent": _IMAGE_PROXY_USER_AGENT,
            "Accept": "image/*,*/*;q=0.8",
        },
    )

    try:
        with urllib.request.urlopen(
            upstream_request, timeout=_IMAGE_PROXY_TIMEOUT
        ) as upstream:
            final_url = upstream.geturl()
            if final_url != raw_url and not _is_safe_remote_image_url(final_url):
                return JsonResponse(
                    {"message": "URL gambar tidak valid."}, status=400
                )

            content_type = (
                upstream.headers.get("Content-Type", "").split(";")[0].strip().lower()
            )
            if not content_type.startswith("image/"):
                return JsonResponse(
                    {"message": "URL bukan gambar."}, status=415
                )

            content_length = upstream.headers.get("Content-Length")
            if content_length:
                try:
                    if int(content_length) > _IMAGE_PROXY_MAX_BYTES:
                        return JsonResponse(
                            {"message": "Ukuran gambar terlalu besar."},
                            status=413,
                        )
                except ValueError:
                    pass

            chunks = []
            total = 0
            while True:
                chunk = upstream.read(64 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > _IMAGE_PROXY_MAX_BYTES:
                    return JsonResponse(
                        {"message": "Ukuran gambar terlalu besar."},
                        status=413,
                    )
                chunks.append(chunk)
    except urllib.error.HTTPError as error:
        return JsonResponse(
            {"message": f"Gagal mengambil gambar ({error.code})."},
            status=502,
        )
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return JsonResponse(
            {"message": "Gagal mengambil gambar."}, status=502
        )

    result = HttpResponse(b"".join(chunks), content_type=content_type)
    result["Cache-Control"] = "public, max-age=86400"
    result["Access-Control-Allow-Origin"] = "*"
    result["X-Content-Type-Options"] = "nosniff"
    return result


class IsPetugasOrReadOnly(permissions.BasePermission):
    """GET terbuka untuk semua; POST/PUT/PATCH/DELETE hanya untuk petugas."""

    message = "Hanya petugas yang dapat mengelola hadiah."

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_authenticated and is_petugas(request.user))


class RewardViewSet(viewsets.ModelViewSet):
    """
    GET    /reward-api/v1/rewards/                 daftar hadiah (?kategori=&maks_poin=&tersedia=1)
    POST   /reward-api/v1/rewards/                 buat hadiah          (petugas)
    GET    /reward-api/v1/rewards/{id}/            detail hadiah
    PUT    /reward-api/v1/rewards/{id}/            ubah hadiah          (petugas)
    PATCH  /reward-api/v1/rewards/{id}/            ubah sebagian        (petugas)
    DELETE /reward-api/v1/rewards/{id}/            hapus hadiah         (petugas)
    POST   /reward-api/v1/rewards/{id}/redeem/     tukar poin dengan hadiah (login)
    GET    /reward-api/v1/rewards/me/              poin, level, voucher, riwayat milik user
    """

    serializer_class = RewardSerializer
    permission_classes = [IsPetugasOrReadOnly]

    def get_queryset(self):
        qs = Reward.objects.all()
        if self.action != "list":
            return qs

        params = self.request.query_params
        kategori = params.get("kategori", "").strip()
        maks_poin = params.get("maks_poin", "").strip()
        tersedia = params.get("tersedia", "").strip()

        if kategori in dict(Reward.KATEGORI_CHOICES):
            qs = qs.filter(kategori=kategori)
        if maks_poin.isdigit():
            qs = qs.filter(harga_poin__lte=int(maks_poin))
        if tersedia == "1":
            qs = qs.filter(stok__gt=0)
        return qs

    def get_serializer_context(self):
        context = super().get_serializer_context()
        user = self.request.user
        context["level"] = info_poin(user)["level"] if user.is_authenticated else 1
        return context

    def destroy(self, request, *args, **kwargs):
        reward = self.get_object()
        nama = reward.nama
        try:
            reward.delete()
        except ProtectedError:
            return Response(
                {
                    "message": (
                        "Hadiah ini sudah pernah ditukar, jadi tidak bisa dihapus. "
                        "Ubah stoknya menjadi 0 jika ingin menandainya habis."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response({"message": f'Hadiah "{nama}" dihapus.'}, status=status.HTTP_200_OK)

    # ---------- aksi khusus ----------

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[permissions.IsAuthenticated],
    )
    def redeem(self, request, pk=None):
        with transaction.atomic():
            # kunci baris user dan hadiah agar klik ganda tidak memotong poin dua kali
            user = get_user_model().objects.select_for_update().get(pk=request.user.pk)
            reward = Reward.objects.select_for_update().filter(pk=pk).first()
            if reward is None:
                return Response(
                    {"message": "Hadiah tidak ditemukan."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            if reward.level_minimal > info_poin(user)["level"]:
                return Response(
                    {"message": "Level kamu belum cukup untuk hadiah ini."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if reward.stok <= 0:
                return Response(
                    {"message": "Stok hadiah habis."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if hitung_poin(user) < reward.harga_poin:
                return Response(
                    {"message": "Poin kamu tidak cukup."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            reward.stok -= 1
            reward.save(update_fields=["stok"])

            redemption = Redemption.objects.create(
                user=user,
                reward=reward,
                poin_dipakai=reward.harga_poin,
                kode=f"WW-{uuid.uuid4().hex[:6].upper()}",
            )
            PointTransaction.objects.create(
                user=user,
                jumlah=-reward.harga_poin,
                alasan=f"Tukar: {reward.nama}",
                referensi=f"redeem-{redemption.pk}",
            )

        return Response(
            {
                "message": f"Berhasil menukar. Kode vouchermu: {redemption.kode}",
                "kode": redemption.kode,
            },
            status=status.HTTP_201_CREATED,
        )

    @method_decorator(never_cache)
    @action(
        detail=False,
        methods=["get"],
        url_path="me",
        permission_classes=[permissions.AllowAny],
    )
    def me(self, request):
        user = request.user
        if not user.is_authenticated:
            return Response(
                {
                    "authenticated": False,
                    "total_poin": 0,
                    "level": 1,
                    "poin_ke_level_berikutnya": 500,
                    "dots": [False] * 10,
                    "redemptions": [],
                    "transaksi": [],
                }
            )

        redemptions = user.redemptions.select_related("reward")[:10]
        transaksi = user.point_transactions.all()[:8]
        return Response(
            {
                **info_poin(user),
                "authenticated": True,
                "redemptions": RedemptionSerializer(redemptions, many=True).data,
                "transaksi": PointTransactionSerializer(transaksi, many=True).data,
            }
        )
