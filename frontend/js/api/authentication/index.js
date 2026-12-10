/* The login flow: login, logout, who am I, change my own password. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const login = (login, password) => transport.post(R.AUTH_LOGIN, {login, password});
export const logout = () => transport.post(R.AUTH_LOGOUT);
export const me = () => transport.get(R.AUTH_ME);
export const changePassword = (current_password, new_password) => transport.post(R.AUTH_PASSWORD, {current_password, new_password});
