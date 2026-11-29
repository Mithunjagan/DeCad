"""Remote CUDA readiness check only; does not train or load a circuit model."""
import json
from pathlib import Path
import subprocess
import ctypes
import platform
import shutil
import time


def main():
    started = time.monotonic()
    report = {'purpose': 'remote_gpu_readiness_only', 'model_training_started': False,
              'production_model_changed': False, 'python_version': platform.python_version(),
              'release_approved': False}
    try:
        executable = shutil.which('nvidia-smi')
        if executable is None:
            executable = next((str(p) for p in (Path('/usr/bin/nvidia-smi'),
                Path('/usr/local/nvidia/bin/nvidia-smi')) if p.is_file()), None)
        report['nvidia_smi_path'] = executable
        report['gpu_device_files'] = [str(p) for p in Path('/dev').glob('nvidia*')]
        try:
            driver = ctypes.CDLL('libcuda.so.1')
            report['cuda_driver_init_result'] = driver.cuInit(0)
        except OSError:
            report['cuda_driver_init_result'] = 'driver_library_unavailable'
        if executable:
            result = subprocess.run([executable], capture_output=True, text=True, timeout=30)
            report['nvidia_smi_exit_code'] = result.returncode
            print(result.stdout, flush=True)
        import torch
        report.update(torch_version=torch.__version__, torch_cuda_build=torch.version.cuda,
                      cuda_available=torch.cuda.is_available())
        if not torch.cuda.is_available(): raise RuntimeError('No CUDA GPU assigned.')
        free, total = torch.cuda.mem_get_info(0)
        capability = torch.cuda.get_device_capability(0)
        # New PyTorch builds may report emulated BF16 on pre-Ampere devices.
        bf16 = capability[0] >= 8 and torch.cuda.is_bf16_supported()
        profile = '7b' if bf16 else '7b-t4'
        required = 12 if bf16 else 13
        report.update(gpu=torch.cuda.get_device_name(0), gpu_count=torch.cuda.device_count(),
                      free_gib=free / 2**30, total_gib=total / 2**30,
                      compute_capability=list(capability), bf16_supported=bf16, selected_profile=profile,
                      profile_free_memory_check_passed=free >= required * 2**30)
        # Verify CUDA backward works without downloading or fine-tuning a model.
        x = torch.randn(256, 256, device='cuda:0', requires_grad=True)
        (x @ x.T).square().mean().backward()
        torch.cuda.synchronize()
        report['cuda_backward_passed'] = bool(torch.isfinite(x.grad).all().item())
        report['status'] = 'gpu_checked_training_data_needs_repair'
        report['training_blocker'] = (
            'Confirmed AMS_0 image/target mismatch; its image shows +0.1 V and VG, '
            'while the target assigns V1=5V. No named U/IC training references in the 729-record set. '
            'Repair/review labels and supply IC-rich data before starting Qwen training.')
    except Exception as exc:
        report.update(status='gpu_probe_failed', reason=f'{type(exc).__name__}: {exc}')
    report['elapsed_seconds'] = round(time.monotonic() - started, 2)
    Path('gpu-readiness.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    if report['status'] == 'gpu_probe_failed': raise SystemExit(1)


if __name__ == '__main__': main()
