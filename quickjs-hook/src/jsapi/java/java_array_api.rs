use crate::ffi;
use crate::jsapi::callback_util::{throw_internal_error, throw_type_error};

pub(super) unsafe extern "C" fn js_java_array_length(
    ctx: *mut ffi::JSContext,
    _this: ffi::JSValue,
    argc: i32,
    _argv: *mut ffi::JSValue,
) -> ffi::JSValue {
    if argc < 1 {
        return throw_type_error(ctx, b"Java._arrayLength(arrayWrapper) requires array arg\0");
    }
    throw_internal_error(ctx, "Java array API is unavailable in this rustFrida build")
}

pub(super) unsafe extern "C" fn js_java_array_get(
    ctx: *mut ffi::JSContext,
    _this: ffi::JSValue,
    argc: i32,
    _argv: *mut ffi::JSValue,
) -> ffi::JSValue {
    if argc < 2 {
        return throw_type_error(ctx, b"Java._arrayGet(arrayWrapper, index, className?) requires array + index\0");
    }
    throw_internal_error(ctx, "Java array API is unavailable in this rustFrida build")
}
