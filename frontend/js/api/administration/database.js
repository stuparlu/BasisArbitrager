/* The database card: size/row counts, cleanup, backup (a browser download) and load (a raw file upload). */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const info = () => transport.get(R.DATABASE);
export const cleanup = () => transport.post(R.DATABASE_CLEANUP);
export const backupUrl = transport.url(R.DATABASE_BACKUP);
export const load = file => transport.upload(R.DATABASE_LOAD, file);
