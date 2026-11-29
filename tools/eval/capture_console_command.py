"""Send one Tcl command only to the owned OrCAD Capture command console."""
import argparse
import ctypes as ct
from ctypes import wintypes as wt


def focus_project(pid):
    user=ct.WinDLL('user32',use_last_error=True);kernel=ct.WinDLL('kernel32')
    user.GetWindowThreadProcessId.argtypes=[wt.HWND,ct.POINTER(wt.DWORD)]
    user.GetClassNameW.argtypes=[wt.HWND,wt.LPWSTR,ct.c_int]
    user.GetWindowTextW.argtypes=[wt.HWND,wt.LPWSTR,ct.c_int]
    user.SendMessageW.argtypes=[wt.HWND,wt.UINT,wt.WPARAM,wt.LPARAM];user.SendMessageW.restype=ct.c_ssize_t
    user.SetFocus.argtypes=[wt.HWND];user.SetForegroundWindow.argtypes=[wt.HWND]
    callback=ct.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM);trees=[];frames=[]
    def child(hwnd,_):
        owner=wt.DWORD();user.GetWindowThreadProcessId(hwnd,ct.byref(owner))
        name=ct.create_unicode_buffer(128);user.GetClassNameW(hwnd,name,128)
        if owner.value==pid and name.value=='SysTreeView32':
            title=ct.create_unicode_buffer(128);user.GetWindowTextW(hwnd,title,128)
            if title.value=='HierarchyView':trees.append(hwnd)
        return True
    def top(hwnd,_):
        owner=wt.DWORD();user.GetWindowThreadProcessId(hwnd,ct.byref(owner))
        if owner.value==pid:
            title=ct.create_unicode_buffer(256);user.GetWindowTextW(hwnd,title,256)
            if title.value.startswith('OrCAD X Professional'):frames.append(hwnd)
            user.EnumChildWindows(hwnd,callback(child),0)
        return True
    user.EnumWindows(callback(top),0)
    if not trees or not frames:return False
    tree=trees[0];owner=wt.DWORD();thread=user.GetWindowThreadProcessId(tree,ct.byref(owner));current=kernel.GetCurrentThreadId()
    attached=user.AttachThreadInput(current,thread,True)
    try:
        user.SetForegroundWindow(frames[0]);user.SetFocus(tree)
        item=user.SendMessageW(tree,0x110A,0,0)
        user.SendMessageW(tree,0x110B,9,item)
    finally:
        if attached:user.AttachThreadInput(current,thread,False)
    return True


def dismiss_known_notice(pid):
    """Acknowledge only known informational/installation notices in our own GUI."""
    user=ct.WinDLL('user32',use_last_error=True)
    user.GetWindowThreadProcessId.argtypes=[wt.HWND,ct.POINTER(wt.DWORD)]
    user.GetClassNameW.argtypes=[wt.HWND,wt.LPWSTR,ct.c_int]
    user.SendMessageW.argtypes=[wt.HWND,wt.UINT,wt.WPARAM,wt.LPARAM]
    user.SendMessageTimeoutW.argtypes=[wt.HWND,wt.UINT,wt.WPARAM,wt.LPARAM,wt.UINT,wt.UINT,ct.POINTER(ct.c_size_t)]
    callback=ct.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM);notices=[]
    def windows(hwnd,_):
        owner=wt.DWORD();user.GetWindowThreadProcessId(hwnd,ct.byref(owner))
        name=ct.create_unicode_buffer(128);user.GetClassNameW(hwnd,name,128)
        if owner.value!=pid or name.value!='#32770':return True
        messages=[];buttons=[]
        def children(child,_):
            result=ct.c_size_t()
            if not user.SendMessageTimeoutW(child,0xE,0,0,2,200,ct.byref(result)):return True
            size=min(result.value,3000)
            if not size:return True
            text=ct.create_unicode_buffer(size+1)
            if user.SendMessageTimeoutW(child,0xD,size+1,ct.addressof(text),2,200,ct.byref(result)):
                messages.append(text.value)
                if text.value=='OK':buttons.append(child)
            return True
        user.EnumChildWindows(hwnd,callback(children),0)
        message=' '.join(messages)
        if buttons and ('ORCAP-1031' in message or 'system is not connected to the internet' in message):
            notices.append(message)
            user.SendMessageW(buttons[0],245,0,0)
        return True
    user.EnumWindows(callback(windows),0)
    return notices


def command(pid,text):
    user=ct.WinDLL('user32',use_last_error=True)
    user.GetWindowThreadProcessId.argtypes=[wt.HWND,ct.POINTER(wt.DWORD)]
    user.GetWindowTextLengthW.argtypes=[wt.HWND]
    user.GetWindowTextW.argtypes=[wt.HWND,wt.LPWSTR,ct.c_int]
    user.SendMessageW.argtypes=[wt.HWND,wt.UINT,wt.WPARAM,wt.LPARAM]
    user.SendMessageW.restype=ct.c_ssize_t
    user.GetClassNameW.argtypes=[wt.HWND,wt.LPWSTR,ct.c_int]
    user.SendMessageTimeoutW.argtypes=[wt.HWND,wt.UINT,wt.WPARAM,wt.LPARAM,wt.UINT,wt.UINT,ct.POINTER(ct.c_size_t)]
    callback=ct.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
    found=[]
    def children(hwnd,_):
        owner=wt.DWORD();user.GetWindowThreadProcessId(hwnd,ct.byref(owner))
        if owner.value!=pid:return True
        name=ct.create_unicode_buffer(128);user.GetClassNameW(hwnd,name,128)
        if name.value!='Edit':return True
        result=ct.c_size_t()
        if not user.SendMessageTimeoutW(hwnd,0xE,0,0,2,1000,ct.byref(result)):return True
        size=result.value
        if size:
            buffer=ct.create_unicode_buffer(size+1)
            if not user.SendMessageTimeoutW(hwnd,0xD,size+1,ct.addressof(buffer),2,1000,ct.byref(result)):return True
            if buffer.value.startswith('Capture>') and buffer.value.rstrip().endswith('Capture>'):
                found.append(hwnd)
        return True
    def windows(hwnd,_):
        owner=wt.DWORD();user.GetWindowThreadProcessId(hwnd,ct.byref(owner))
        if owner.value==pid:user.EnumChildWindows(hwnd,callback(children),0)
        return True
    user.EnumWindows(callback(windows),0)
    if len(found)!=1:raise RuntimeError(f'Expected one idle Capture console in process {pid}, found {len(found)}')
    hwnd=found[0]
    user.SendMessageW(hwnd,0xB1,-1,-1) # selection at end; no history is replaced
    for ch in text:user.SendMessageW(hwnd,0x102,ord(ch),0)
    user.SendMessageW(hwnd,0x100,13,0)
    user.SendMessageW(hwnd,0x102,13,0)
    user.SendMessageW(hwnd,0x101,13,0)
    print('Command delivered to owned Capture console',pid,hwnd)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pid',type=int,required=True)
    parser.add_argument('--command',required=True)
    args=parser.parse_args();command(args.pid,args.command)
