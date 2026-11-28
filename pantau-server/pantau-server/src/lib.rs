#[macro_use]
extern crate rocket;
extern crate rocket_cors;

extern crate serde;
extern crate serde_json;

extern crate chrono;

#[cfg(target_os = "android")]
#[macro_use]
extern crate lazy_static;

#[macro_use]
extern crate log;
extern crate fern;

extern crate toml;

#[macro_use]
pub mod macros;
pub mod config;
pub mod device_id;
pub mod dirs;
pub mod endpoints;
pub mod hostname;
pub mod logging;
pub mod panic_guard;
pub mod version;

#[cfg(target_os = "android")]
pub mod android;

extern crate pantau_datastore;
extern crate pantau_models;
extern crate pantau_query;
extern crate pantau_transform;
